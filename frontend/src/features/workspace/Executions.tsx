import { useRef, useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../../api/client'
import { Badge, Button, DataTable } from '../../components/ui'
import type { Page } from '../../types/api'
import { displayLabel, formatDuration } from '../../utils/format'
import { DemoExecutions } from './Showcase'
import { Evidence } from './Evidence'
import { Detail, ModuleTitle, Pagination, ReadState, RowButton, Select, active, canWrite, formattedDate, mutationError,
  PAGE_SIZE, scope, usePage, useRead, useWorkspace } from './shared'

interface Job { id: string; project_id: string; runner: string; status: string; cancel_requested: boolean; created_at: string;
  started_at: string | null; completed_at: string | null; duration_ms: number | null; diagnostic: string | null }
interface Result { id: string; status: string; test_case_snapshot: { scenario?: string; title?: string }; expected_result: string;
  actual_result: string | null; duration_ms: number | null }
interface Suite { id: string; name: string }
interface RecordedRun { id: string; engine_type: string; status: string; created_at: string; duration_ms: number | null; total_tests: number }
const statuses = ['QUEUED', 'RUNNING', 'PASSED', 'FAILED', 'ERROR', 'CANCELLED', 'TIMED_OUT']
const approved = ['API', 'BROWSER', 'DATABASE', 'PERFORMANCE'] as const
type Runner = typeof approved[number]
const resultColumns = ['Scenario', 'Status', 'Expected', 'Actual', 'Duration']

function RunResults({ path }: { path: string }) {
  const [offset, setOffset] = useState(0)
  const limit = 15
  const query = useRead<{ items: Result[]; total?: number }>(path, { limit: limit + 1, offset })
  const rows = query.data?.items ?? []
  return <><h3 className="module-subhead">Scenario results</h3>
    <ReadState query={query} empty={!rows.length}><DataTable columns={resultColumns}>
      {rows.slice(0, limit).map((row) => <tr key={row.id}><td>{row.test_case_snapshot.scenario ?? row.test_case_snapshot.title ?? 'Recorded scenario'}</td>
        <td><Badge value={row.status} /></td><td>{row.expected_result}</td><td>{row.actual_result ?? '—'}</td><td>{formatDuration(row.duration_ms)}</td></tr>)}
    </DataTable></ReadState>
    {(offset > 0 || rows.length > limit) && <div className="pagination"><span>Page {offset / limit + 1}</span>
      <Button variant="secondary" disabled={!offset} onClick={() => setOffset(offset - limit)}>Previous results</Button>
      <Button variant="secondary" disabled={rows.length <= limit} onClick={() => setOffset(offset + limit)}>Next results</Button></div>}
  </>
}
function RunForm({ close, queued }: { close: () => void; queued: (id: string) => void }) {
  const workspace = useWorkspace()
  const [project, setProject] = useState(workspace.project)
  const [suite, setSuite] = useState('')
  const [runner, setRunner] = useState<Runner>('API')
  const [timeout, setTimeoutSeconds] = useState('240')
  const [error, setError] = useState('')
  const attempt = useRef({ body: '', key: '' })
  const suites = useRead<Page<Suite>>('/test-suites', { project_id: project, status: 'ACTIVE', limit: 100 }, Boolean(project))
  const cache = useQueryClient()
  const mutation = useMutation({
    mutationFn: async (payload: object) => {
      const body = JSON.stringify(payload)
      if (attempt.current.body !== body) attempt.current = { body, key: crypto.randomUUID() }
      return (await api.post<Job>('/executions', payload, { headers: { 'Idempotency-Key': attempt.current.key } })).data
    },
    onSuccess: (job) => {
      void cache.invalidateQueries({ queryKey: ['/executions'] })
      void cache.invalidateQueries({ queryKey: ['overview'] })
      queued(job.id)
    },
    onError: (cause) => setError(mutationError(cause)),
  })
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    if (!project || !suite || !approved.includes(runner)) return
    mutation.mutate({ project_id: project, suite_id: suite, runner, timeout_seconds: Number(timeout) })
  }
  return <Detail title="Queue an approved execution" close={close}><form className="module-form" onSubmit={submit}>
    <p className="section-note">The selected suite scopes the execution record. The runner executes the fixed QualityShop verification scenarios for its engine.</p>
    <label>Project<select name="project" required value={project} onChange={(event) => { setProject(event.target.value); setSuite('') }}>
      <option value="">Choose a project</option>{workspace.projects.map((entry) => <option value={entry.id} key={entry.id}>{entry.name}</option>)}</select></label>
    <label>Suite<select name="suite" aria-label="Suite" required disabled={!project || suites.isPending || suites.isError} value={suite} onChange={(event) => setSuite(event.target.value)}>
      <option value="">{suites.isError ? 'Unable to load suites' : !suites.data?.items.length ? 'No active suites loaded' : 'Choose a suite'}</option>
      {suites.data?.items.map((entry) => <option value={entry.id} key={entry.id}>{entry.name}</option>)}</select></label>
    <label>Runner<select name="runner" aria-label="Runner" value={runner} onChange={(event) => setRunner(event.target.value as Runner)}>{approved.map((value) =>
      <option value={value} key={value}>{displayLabel(value)}</option>)}</select></label>
    <label>Timeout in seconds<input type="number" required min="5" max="900" value={timeout} onChange={(event) => setTimeoutSeconds(event.target.value)} /></label>
    {error && <p className="inline-error" role="alert">{error}</p>}
    <div><Button type="submit" disabled={!suite} busy={mutation.isPending}>Queue execution</Button></div>
  </form></Detail>
}
function JobDetails({ id, writable, close }: { id: string; writable: boolean; close: () => void }) {
  const path = `/executions/${id}`
  const cache = useQueryClient()
  const query = useQuery({
    queryKey: [path],
    queryFn: async ({ signal }) => (await api.get<Job>(path, { signal })).data,
    refetchInterval: (current) => current.state.data && active(current.state.data.status) ? 3000 : false,
  })
  const cancel = useMutation({
    mutationFn: async () => (await api.post<Job>(`${path}/cancel`)).data,
    onSuccess: (job) => {
      cache.setQueryData([path], job)
      void cache.invalidateQueries({ queryKey: ['/executions'] })
      void cache.invalidateQueries({ queryKey: ['overview'] })
    },
  })
  const job = query.data
  return <Detail title={job ? `${displayLabel(job.runner)} execution` : 'Execution details'} close={close} action={writable && job && active(job.status) &&
    <Button variant="secondary" onClick={() => cancel.mutate()} busy={cancel.isPending} disabled={job.cancel_requested}>Cancel execution</Button>}>
    <ReadState query={query}>{job && <>
      <div className="module-badges"><Badge value={job.status} /><span>{formattedDate(job.created_at)} · {formatDuration(job.duration_ms)}</span>
        {job.cancel_requested && active(job.status) && <span>Cancellation requested</span>}</div>
      {job.diagnostic && <p className="section-note">{displayLabel(job.diagnostic)}</p>}
      {cancel.isError && <p className="inline-error" role="alert">{mutationError(cancel.error)}</p>}
      {active(job.status) ? <p className="section-note" role="status">This execution is active. Status updates automatically.</p> :
        <><RunResults path={`${path}/results`} /><Evidence jobId={job.id} /></>}
    </>}</ReadState>
  </Detail>
}
function RecordedHistory({ demo, project }: { demo: boolean; project: string }) {
  const [offset, setOffset] = useState(0)
  const [record, setRecord] = useState<RecordedRun | null>(null)
  const query = usePage<RecordedRun>('/test-runs', { ...scope(project), source: demo ? 'SYNTHETIC' : 'EXECUTION',
    origin: demo ? undefined : 'LOCAL_CLI' }, offset)
  return <>
    {record && <Detail title={demo ? 'Synthetic run results' : 'Recorded run results'} close={() => setRecord(null)}>
      <RunResults key={record.id} path={`/test-runs/${record.id}/results`} /></Detail>}
    <section className="panel module-panel"><h2 className="module-subhead">{demo ? 'Synthetic sample history' : 'Local CLI history'}</h2>
      <ReadState query={query} empty={!query.data?.items.length}><DataTable columns={['Engine', 'Status', 'Tests', 'Recorded']}>
        {query.data?.items.map((row) => <tr key={row.id}><td><RowButton label={displayLabel(row.engine_type)} select={() => setRecord(row)} /></td>
          <td><Badge value={row.status} /></td><td>{row.total_tests}</td><td>{formattedDate(row.created_at)}</td></tr>)}</DataTable></ReadState>
      <Pagination offset={offset} total={query.data?.total ?? 0} setOffset={setOffset} /></section>
  </>
}
function Jobs({ project, writable, hasProjects }: { project: string; writable: boolean; hasProjects: boolean }) {
  const [offset, setOffset] = useState(0)
  const [status, setStatus] = useState('')
  const [selected, setSelected] = useState('')
  const [showQueue, setShowQueue] = useState(false)
  const params = { ...scope(project), status: status || undefined, limit: PAGE_SIZE, offset }
  const query = useQuery({
    queryKey: ['/executions', params],
    queryFn: async ({ signal }) => (await api.get<Page<Job>>('/executions', { params, signal })).data,
    refetchInterval: (current) => current.state.data?.items.some((job) => active(job.status)) ? 5000 : false,
  })
  return <>
    <ModuleTitle title="Executions" description="Queue approved runners and inspect recorded outcomes."
      action={writable && <Button disabled={!hasProjects} onClick={() => setShowQueue(true)}>Run tests</Button>} />
    {showQueue && <RunForm close={() => setShowQueue(false)} queued={(id) => {
      setSelected(id); setShowQueue(false); setStatus(''); setOffset(0)
    }} />}
    {selected && <JobDetails key={selected} id={selected} writable={writable} close={() => setSelected('')} />}
    <section className="panel module-panel"><div className="module-tools"><Select all="All statuses" label="Status" value={status} values={statuses}
      onChange={(value) => { setStatus(value); setOffset(0) }} /></div>
      <ReadState query={query} empty={!query.data?.items.length}><DataTable columns={['Runner', 'Status', 'Queued', 'Duration']}>
        {query.data?.items.map((job) => <tr key={job.id}><td><RowButton label={`${displayLabel(job.runner)} · ${job.id.slice(0, 8)}`} select={() => setSelected(job.id)} /></td>
          <td><Badge value={job.status} /></td><td>{formattedDate(job.created_at)}</td><td>{formatDuration(job.duration_ms)}</td></tr>)}
      </DataTable></ReadState><Pagination offset={offset} total={query.data?.total ?? 0} setOffset={setOffset} />
    </section>
  </>
}
export function Executions() {
  const { profile, project, projects } = useWorkspace()
  if (profile.is_demo) return <><ModuleTitle title="Executions" description="Explore published verification and separate synthetic sample history." />
    <DemoExecutions /><RecordedHistory demo project={project} /></>
  return <><Jobs project={project} writable={canWrite(profile)} hasProjects={Boolean(projects.length)} />
    <RecordedHistory demo={false} project={project} /></>
}
