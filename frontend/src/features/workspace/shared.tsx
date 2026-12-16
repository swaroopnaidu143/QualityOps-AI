import type { ReactNode } from 'react'
import { useOutletContext } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight, X } from 'lucide-react'
import { api, responseStatus } from '../../api/client'
import { Button, EmptyState, ErrorState, LoadingSkeleton } from '../../components/ui'
import type { Page, Profile, Project } from '../../types/api'
import { displayLabel } from '../../utils/format'

export const PAGE_SIZE = 15
export interface Workspace { profile: Profile; project: string; projects: Project[] }
export const useWorkspace = () => useOutletContext<Workspace>()
export const canWrite = (profile: Profile) => !profile.is_demo && ['ADMIN', 'ENGINEER'].includes(profile.role)
export const scope = (project: string) => ({ project_id: project || undefined })
export const active = (status: string) => ['QUEUED', 'RUNNING'].includes(status)
export const formattedDate = (value: string) => new Date(value).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })

export function useRead<T>(path: string, params: object = {}, enabled = true) {
  return useQuery({
    queryKey: [path, params], enabled,
    queryFn: async ({ signal }) => (await api.get<T>(path, { params, signal })).data,
  })
}
export function usePage<T>(path: string, params: object, offset: number) {
  return useRead<Page<T>>(path, { ...params, offset, limit: PAGE_SIZE })
}
export function mutationError(error: unknown) {
  switch (responseStatus(error)) {
    case 403: return 'Your account does not have permission for this action.'
    case 404: return 'This record is unavailable in your project.'
    case 409: return 'The request conflicts with an existing record or its current state. Refresh and try again.'
    case 422: return 'Some fields are invalid. Review the form and try again.'
    default: return 'The request could not be completed. Please try again.'
  }
}
export function ModuleTitle({ title, description, action }: { title: string; description: string; action?: ReactNode }) {
  return <div className="dashboard-heading module-heading"><div><p className="eyebrow"><span />WORKSPACE</p><h1>{title}</h1><p>{description}</p></div>{action}</div>
}
export function ReadState({ query, empty = false, children }: {
  query: { isPending: boolean; isError: boolean; refetch: () => unknown }; empty?: boolean; children: ReactNode
}) {
  if (query.isPending) return <LoadingSkeleton />
  if (query.isError) return <ErrorState title="Unable to load records" message="Check your workspace connection and try again." retry={() => void query.refetch()} />
  if (empty) return <EmptyState title="No matching records" message="Try changing the project or filters." />
  return children
}
export function Pagination({ offset, total, setOffset, size = PAGE_SIZE }: { offset: number; total: number; setOffset: (offset: number) => void; size?: number }) {
  if (!total && !offset) return null
  return <div className="pagination"><span>{total ? `${Math.min(offset + 1, total)}–${Math.min(offset + size, total)} of ${total}` : 'No records'}</span>
    <Button variant="secondary" aria-label="Previous page" onClick={() => setOffset(Math.max(0, offset - size))} disabled={!offset}><ChevronLeft size={16} /></Button>
    <Button variant="secondary" aria-label="Next page" onClick={() => setOffset(offset + size)} disabled={offset + size >= total}><ChevronRight size={16} /></Button>
  </div>
}
export function Select({ label, value, values, onChange, all }: { label: string; value: string; values: readonly string[]; onChange: (value: string) => void; all?: string }) {
  return <label className="module-filter">{label}<select aria-label={label} value={value} onChange={(event) => onChange(event.target.value)}>
    {all && <option value="">{all}</option>}{values.map((entry) => <option value={entry} key={entry}>{displayLabel(entry)}</option>)}
  </select></label>
}
export function Detail({ title, children, close, action }: { title: string; children: ReactNode; close: () => void; action?: ReactNode }) {
  return <section className="panel module-detail"><div className="detail-heading"><h2>{title}</h2><div>
    {action}<Button variant="ghost" aria-label="Close details" onClick={close}><X size={17} /></Button></div></div>{children}</section>
}
export function RowButton({ label, select }: { label: string; select: () => void }) {
  return <button className="row-link" onClick={select}>{label}</button>
}
