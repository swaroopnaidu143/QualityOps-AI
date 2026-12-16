import type { InternalAxiosRequestConfig } from 'axios'
import { api, publicApi, responseStatus } from '../api/client'
import type { Profile, TokenResponse } from '../types/api'
import { queryClient } from './query'

interface AuthState {
  phase: 'loading' | 'guest' | 'authenticated'
  profile: Profile | null
  message?: string
}
interface AuthRequest extends InternalAxiosRequestConfig { retried?: boolean; authRevision?: number }

const hint = 'qualityops-session'
let state: AuthState = { phase: 'loading', profile: null }
let token: string | undefined
let revision = 0
let refreshPromise: Promise<string | null> | undefined
let startup: Promise<void> | undefined
const subscribers = new Set<() => void>()

function publish(next: AuthState) {
  state = next
  subscribers.forEach((notify) => notify())
}

function clearSession(message?: string) {
  revision += 1
  token = undefined
  sessionStorage.removeItem(hint)
  queryClient.clear()
  publish({ phase: 'guest', profile: null, message })
}

function refresh() {
  if (refreshPromise) return refreshPromise
  const current = revision
  const rotate = () => publicApi.post<TokenResponse>('/auth/refresh')
  const request = async () => navigator.locks ? await navigator.locks.request('qualityops-refresh', rotate) : await rotate()
  refreshPromise = request().then(({ data }) => {
    if (current !== revision) return null
    token = data.access_token
    return data.access_token
  }).catch((error: unknown) => {
    if (current === revision) {
      const message = state.phase === 'authenticated' ? 'Your session ended. Please sign in again.' : undefined
      if (responseStatus(error) === 401) clearSession(message)
    }
    return null
  }).finally(() => { refreshPromise = undefined })
  return refreshPromise
}

async function profileFor(accessToken: string) {
  return (await publicApi.get<Profile>('/auth/me', { headers: { Authorization: `Bearer ${accessToken}` } })).data
}

api.interceptors.request.use((config: AuthRequest) => {
  if (token) config.headers.set('Authorization', `Bearer ${token}`)
  config.authRevision = revision
  return config
})

api.interceptors.response.use(undefined, async (error: unknown) => {
  if (responseStatus(error) !== 401 || typeof error !== 'object' || error === null || !('config' in error)) throw error
  const config = error.config as AuthRequest | undefined
  if (!config || config.retried || state.phase !== 'authenticated' || config.authRevision !== revision) throw error
  if (state.profile?.is_demo) {
    clearSession('Your demo session ended. You can start a new demo anytime.')
    throw error
  }
  config.retried = true
  const accessToken = config.headers.get('Authorization') === `Bearer ${token}` ? await refresh() : token
  if (!accessToken || config.authRevision !== revision) throw error
  return api.request(config)
})

async function establish(path: '/auth/login' | '/auth/demo', body?: { email: string; password: string }) {
  revision += 1
  const current = revision
  const { data } = await publicApi.post<TokenResponse>(path, body)
  const profile = await profileFor(data.access_token)
  if (revision !== current) return
  queryClient.clear()
  token = data.access_token
  if (profile.is_demo) sessionStorage.removeItem(hint)
  else sessionStorage.setItem(hint, '1')
  publish({ phase: 'authenticated', profile })
}

export const auth = {
  subscribe(callback: () => void) {
    subscribers.add(callback)
    return () => { subscribers.delete(callback) }
  },
  snapshot: () => state,
  restore() {
    startup ??= (async () => {
      const current = revision
      if (!sessionStorage.getItem(hint)) {
        publish({ phase: 'guest', profile: null })
        return
      }
      const accessToken = await refresh()
      if (current !== revision) return
      if (!accessToken) {
        clearSession('Could not restore your session. Please sign in again.')
        return
      }
      try {
        const profile = await profileFor(accessToken)
        if (current === revision) publish({ phase: 'authenticated', profile })
      } catch {
        if (current === revision) clearSession('Could not restore your session. Please sign in again.')
      }
    })()
    return startup
  },
  login: (email: string, password: string) => establish('/auth/login', { email, password }),
  demo: () => establish('/auth/demo'),
  async logout() {
    try {
      await api.post('/auth/logout')
      clearSession()
      return true
    } catch {
      // The session cookie can only be cleared by the API. Always remove this tab’s access.
      clearSession()
      return false
    }
  },
}
