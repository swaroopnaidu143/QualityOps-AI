import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../../api/client'
import { Badge, Button, DataTable } from '../../components/ui'
import { Evidence } from './Evidence'
import { DemoDefects } from './Showcase'
import { canWrite, Detail, ModuleTitle, mutationError, Pagination, ReadState, RowButton, scope, Select, usePage, useRead, useWorkspace } from './shared'

interface Defect { id: string; title: string; severity: string; status: string; occurrence_count: number; description: string;
  expected_result: string | null; actual_result: string | null; execution_id: string | null; evidence_refs: string[]; reproduction_steps: string[] }
const states = ['OPEN', 'INVESTIGATING', 'RESOLVED', 'CLOSED', 'REOPENED']
const severity = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
const transitions: Record<string, string[]> = {
  OPEN: ['INVESTIGATING', 'RESOLVED'], INVESTIGATING: ['RESOLVED'], RESOLVED: ['CLOSED', 'REOPENED'],
  CLOSED: ['REOPENED'], REOPENED: ['INVESTIGATING', 'RESOLVED'],
}

function DefectDetails({ id, close, writable }: { id: string; close: () => void; writable: boolean }) {
  const path = `/defects/${id}`
  const query = useRead<Defect>(path)
  const [status, setStatus] = useState('')
  const cache = useQueryClient()
  const mutation = useMutation({
    mutationFn: () => api.patch<Defect>(path, { status }),
    onSuccess: async () => {
      setStatus('')
      await cache.invalidateQueries({ predicate: ({ queryKey }) => (queryKey[0] === path || queryKey[0] === '/defects' || queryKey[0] === 'overview') })
    },
  })
  const row = query.data
  return <Detail title={row?.title ?? 'Defect details'} close={close}><ReadState query={query}>{row && <>
    <div className="module-badges"><Badge value={row.status} /><Badge value={row.severity} /><span>{row.occurrence_count} occurrences</span></div>
    <p className="section-note">{row.description}</p>
    <div className="comparison"><div><h3>Expected result</h3><p>{row.expected_result ?? 'Unavailable'}</p></div>
      <div><h3>Actual result</h3><p>{row.actual_result ?? 'Unavailable'}</p></div></div>
    {!!row.reproduction_steps.length && <div className="case-spec"><h3>Reproduction steps</h3><ol>{row.reproduction_steps.map((step, index) => <li key={index}>{step}</li>)}</ol></div>}
    {writable && <form className="module-tools" onSubmit={(event) => { event.preventDefault(); if (status) mutation.mutate() }}>
      <Select label="Change status" all="Choose a transition" values={transitions[row.status] ?? []} value={status} onChange={setStatus} />
      <Button type="submit" disabled={!status} busy={mutation.isPending}>Update status</Button>
    </form>}
    {mutation.isError && <p className="inline-error" role="alert">{mutationError(mutation.error)}</p>}
    {row.execution_id && row.evidence_refs.length > 0 && <Evidence jobId={row.execution_id} only={row.evidence_refs} />}
  </>}</ReadState></Detail>
}

function EngineeringDefects() {
  const { project, profile } = useWorkspace()
  const [status, setStatus] = useState('')
  const [level, setLevel] = useState('')
  const [id, setId] = useState('')
  const [offset, setOffset] = useState(0)
  const query = usePage<Defect>('/defects', { ...scope(project), status: status || undefined, severity: level || undefined }, offset)
  return <><ModuleTitle title="Defects" description="Inspect assertion failures, their evidence and recorded occurrences." />
    {id && <DefectDetails id={id} key={id} close={() => setId('')} writable={canWrite(profile)} />}
    <section className="panel module-panel"><div className="module-tools">
      <Select label="Status" all="All statuses" value={status} values={states} onChange={(value) => { setStatus(value); setOffset(0) }} />
      <Select label="Severity" all="All severities" value={level} values={severity} onChange={(value) => { setLevel(value); setOffset(0) }} />
    </div><ReadState query={query} empty={!query.data?.items.length}>
      <DataTable columns={['Defect', 'Severity', 'Status', 'Occurrences']}>{query.data?.items.map((row) => <tr key={row.id}>
        <td><RowButton label={row.title} select={() => setId(row.id)} /></td><td><Badge value={row.severity} /></td><td><Badge value={row.status} /></td><td>{row.occurrence_count}</td>
      </tr>)}</DataTable></ReadState><Pagination offset={offset} total={query.data?.total ?? 0} setOffset={setOffset} /></section>
  </>
}
export function Defects() {
  const { profile } = useWorkspace()
  return profile.is_demo ? <><ModuleTitle title="Defects" description={`See how a controlled checkout failure was reproduced and verified.`} /><DemoDefects /></> : <EngineeringDefects />
}
