import { useSyncExternalStore } from 'react'
import { auth } from '../services/auth'

export const useAuth = () => useSyncExternalStore(auth.subscribe, auth.snapshot)
