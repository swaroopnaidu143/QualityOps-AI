import { QueryClient } from '@tanstack/react-query'
import { responseStatus } from '../api/client'

export const queryClient = new QueryClient({
  defaultOptions: { queries: {
    staleTime: 30_000,
    retry: (count, error) => count < 1 && ![401, 403, 404].includes(responseStatus(error) ?? 0),
    refetchOnWindowFocus: false,
  } },
})
