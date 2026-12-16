import { useQuery } from '@tanstack/react-query'
import { api } from '../../api/client'
import type { Overview, Page, Project } from '../../types/api'

export const useProjects = () => useQuery({
  queryKey: ['projects'],
  queryFn: async ({ signal }) => (await api.get<Page<Project>>('/projects', { signal, params: { limit: 100, status: 'active' } })).data,
})

export const useOverview = (projectId: string, days: string, enabled: boolean) => useQuery({
  queryKey: ['overview', projectId, days],
  enabled,
  queryFn: async ({ signal }) => (await api.get<Overview>('/dashboard/overview', {
    signal, params: { project_id: projectId || undefined, days: days || undefined },
  })).data,
})
