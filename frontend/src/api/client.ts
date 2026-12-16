import axios from 'axios'

export const publicApi = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL?.trim() || `${window.location.protocol}//${window.location.hostname}:8100/api/v1`,
  timeout: 12000,
  withCredentials: true,
})
export const api = axios.create(publicApi.defaults)

export function responseStatus(error: unknown) {
  return axios.isAxiosError(error) ? error.response?.status : undefined
}

export function authError(error: unknown, demo = false) {
  switch (responseStatus(error)) {
    case 401: return 'Email or password is incorrect.'
    case 403: return 'This browser origin is not trusted. Open the configured local website.'
    case 404: return demo ? 'The demo is currently unavailable.' : 'Sign-in is currently unavailable.'
    case 429: return 'Too many attempts. Wait a moment and try again.'
    default: return demo ? 'The demo could not start. Please try again.' : 'Unable to sign in. Please try again.'
  }
}
