export type Role = 'ADMIN' | 'ENGINEER' | 'VIEWER'

export interface Profile {
  id: string | null
  full_name: string
  email: string | null
  role: Role
  is_demo: boolean
}

export interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: Profile
}

export interface Project { id: string; name: string; slug: string }
export interface Page<T> { items: T[]; total: number }

export interface Execution {
  id: string
  project_id: string
  engine: string
  status: string
  created_at: string
  duration_ms: number | null
}

export interface Defect {
  id: string
  title: string
  severity: string
  status: string
  occurrence_count: number
}

export interface SeriesPoint { name: string; value: number }
export interface Overview {
  synthetic: boolean
  test_cases: number
  executions: number
  passed: number
  failed: number
  pass_percentage: number | null
  open_defects: number | null
  critical_defects: number | null
  active_workers: number | null
  worker_queues: SeriesPoint[]
  average_duration_ms: number | null
  statuses: SeriesPoint[]
  engines: SeriesPoint[]
  severities: SeriesPoint[]
  trend: SeriesPoint[]
  recent_executions: Execution[]
  recent_defects: Defect[]
  data_quality: { checks: number; flagged: number } | null
}
