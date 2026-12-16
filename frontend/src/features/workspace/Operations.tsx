import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Link } from 'react-router-dom'
import { Activity, Database, Clock3 } from 'lucide-react'
import { api, responseStatus } from '../../api/client'
import { Badge, Button, ChartCard, DataTable, EmptyState, MetricCard } from '../../components/ui'
import { displayLabel, formatDuration, formatNumber } from '../../utils/format'
import { canWrite, Detail, formattedDate, ModuleTitle, mutationError, Pagination, ReadState, RowButton, scope,
  usePage, useRead, useWorkspace } from './shared'

interface Step { action: string; expected: string }
interface Suggestion { category: string; title: string; expected_result: string; steps: Step[] }
interface Hypothesis { classification: string; summary: string; hypothesis: string; remediation: string }
interface Insight { id: string; kind: string; state: string; provider: string; model: string; created_at: string;
  input_context: { topic?: string; run_id?: string; fallback?: boolean }; result_id: string | null;
  output: { scenarios?: Suggestion[] } & Partial<Hypothesis> }
interface Failure { id: string; run_id: string; engine: string; category: string | null; status: string; created_at: string }
interface Examples { scenarios: Suggestion[]; analysis: Hypothesis }

function Scenarios({ scenarios }: { scenarios: Suggestion[] }) {
  return <div className="case-spec">{scenarios.map((scenario) => <section key={scenario.category}>
    <h3>{displayLabel(scenario.category)} · {scenario.title}</h3><ol>{scenario.steps.map((step, index) =>
      <li key={index}>{step.action} <small>{step.expected}</small></li>)}</ol>
    <p><strong>Expected:</strong> {scenario.expected_result}</p></section>)}</div>
}
function AnalysisView({ data }: { data: Partial<Hypothesis> }) {
  return <div className="case-spec"><h3>{displayLabel(data.classification ?? 'UNKNOWN')}</h3><p>{data.summary}</p>
    <h3>Root-cause hypothesis</h3><p>{data.hypothesis}</p><h3>Suggested remediation</h3><p>{data.remediation}</p></div>
}
function InsightDetails({ record, writable, close }: { record: Insight; writable: boolean; close: () => void }) {
  const [review, setReview] = useState(JSON.stringify(record.output.scenarios ?? [], null, 2))
  const [error, setError] = useState('')
  const cache = useQueryClient()
  const approval = useMutation({
    mutationFn: async () => {
      let scenarios: unknown
      try { scenarios = JSON.parse(review) } catch { throw new SyntaxError('Enter valid scenario JSON before approval.') }
      await api.post(`/insights/${record.id}/approve`, { scenarios })
    },
    onSuccess: async () => {
      await Promise.all([cache.invalidateQueries({ queryKey: ['/insights'] }),
        cache.invalidateQueries({ predicate: ({ queryKey }) => typeof queryKey[0] === 'string' && queryKey[0].startsWith('/test-cases') })])
      close()
    },
    onError: (cause) => setError(cause instanceof SyntaxError ? cause.message : mutationError(cause)),
  })
  return <Detail title={record.output.scenarios ? 'Review generated scenarios' : 'Recorded failure analysis'} close={close}>
    <p className="section-note">{record.provider === 'offline' ? 'Deterministic offline rules' : `LLM provider: ${record.provider}`} · {record.model}
      {record.input_context.fallback && ' · Provider unavailable; offline fallback used.'}</p>
    {record.output.scenarios ? <Scenarios scenarios={record.output.scenarios} /> : <AnalysisView data={record.output} />}
    {record.result_id && <p className="section-note">Evidence result: {record.result_id}{record.input_context.run_id && ` · Run: ${record.input_context.run_id}`}</p>}
    {writable && record.state === 'PENDING' && <form className="module-form" onSubmit={(event) => { event.preventDefault(); setError(''); approval.mutate() }}>
      <label>Review and edit scenario JSON<textarea rows={10} value={review} onChange={(event) => setReview(event.target.value)} /></label>
      <p className="section-note">Approval saves draft test cases. The text remains a specification for engineer review.</p>
      <div><Button type="submit" busy={approval.isPending}>Approve as draft cases</Button></div>
      {error && <p className="inline-error" role="alert">{error}</p>}
    </form>}
  </Detail>
}
function EngineeringInsights({ analysis }: { analysis: boolean }) {
  const { project, projects, profile } = useWorkspace()
  const [selected, setSelected] = useState(project)
  const [requirements, setRequirements] = useState('')
  const [failure, setFailure] = useState('')
  const [current, setCurrent] = useState<Insight | null>(null)
  const [error, setError] = useState('')
  const [offset, setOffset] = useState(0)
  const writable = canWrite(profile)
  const failures = useRead<{ items: Failure[] }>('/insights/failed-results', { project_id: selected }, analysis && writable && Boolean(selected))
  const query = usePage<Insight>('/insights', { ...scope(project), kind: analysis ? 'FAILURE_ANALYSIS' : 'TEST_GENERATION' }, offset)
  const cache = useQueryClient()
  const mutation = useMutation({
    mutationFn: async () => (await api.post<Insight>(analysis ? '/insights/failure-analysis' : '/insights/test-generation',
      analysis ? { result_id: failure } : { project_id: selected, requirement: requirements.trim() })).data,
    onSuccess: (record) => { setCurrent(record); setOffset(0); void cache.invalidateQueries({ queryKey: ['/insights'] }) },
    onError: (cause) => setError(responseStatus(cause) === 429 ? 'Rate limit reached. Try again shortly.' : mutationError(cause)),
  })
  return <>
    {writable && <section className="panel module-panel"><form className="module-form" onSubmit={(event) => {
      event.preventDefault(); setError(''); mutation.mutate()
    }}>
      <label>Project<select aria-label="Analysis project" required value={selected} onChange={(event) => { setSelected(event.target.value); setFailure('') }}>
        <option value="">Choose a project</option>{projects.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      {analysis ? <label>Failed result<select aria-label="Failed result" required value={failure} disabled={!failures.data?.items.length}
        onChange={(event) => setFailure(event.target.value)}><option value="">{failures.isError ? 'Could not load results' : 'Choose a stored result'}</option>
        {failures.data?.items.map((item) => <option key={item.id} value={item.id}>
          {formattedDate(item.created_at)} · {displayLabel(item.engine)} · {displayLabel(item.category ?? item.status)} · {item.id.slice(0, 8)}
        </option>)}</select></label> : <label>Software requirements<textarea required minLength={8} maxLength={2500} value={requirements}
          onChange={(event) => setRequirements(event.target.value)} /></label>}
      <p className="section-note">External requests receive a controlled topic or failure category if an LLM provider is enabled.</p>
      <div><Button type="submit" busy={mutation.isPending} disabled={!selected || (analysis && !failure)}>
        {analysis ? 'Analyze recorded failure' : 'Generate review candidates'}</Button></div>
      {error && <p className="inline-error" role="alert">{error}</p>}
    </form></section>}
    {current && <InsightDetails key={current.id} record={current} writable={writable} close={() => setCurrent(null)} />}
    <section className="panel module-panel"><h2 className="module-subhead">History</h2>
      <ReadState query={query} empty={!query.data?.items.length}><DataTable columns={['Record', 'Provider', 'Model', 'Status']}>
        {query.data?.items.map((row) => <tr key={row.id}><td><RowButton label={`${formattedDate(row.created_at)} · ${row.id.slice(0, 8)}`} select={() => setCurrent(row)} /></td>
          <td>{row.provider}</td><td>{row.model}</td><td><Badge value={row.state} /></td></tr>)}
      </DataTable></ReadState><Pagination offset={offset} total={query.data?.total ?? 0} setOffset={setOffset} />
    </section>
  </>
}
function DemoInsights({ analysis }: { analysis: boolean }) {
  const query = useRead<Examples>('/insights/examples')
  return <ReadState query={query}>{query.data && <ChartCard title="Offline rule-based example" description="A deterministic demonstration. No LLM provider was used.">
    {analysis ? <AnalysisView data={query.data.analysis} /> : <Scenarios scenarios={query.data.scenarios} />}
  </ChartCard>}</ReadState>
}
export function AIWorkspace({ analysis = false }: { analysis?: boolean }) {
  const { profile } = useWorkspace()
  return <><ModuleTitle title={analysis ? 'AI Failure Analysis' : 'AI Testing'}
    description={analysis ? 'Review hypotheses grounded in stored execution outcomes.' : 'Generate structured test candidates for engineer review.'} />
    {profile.is_demo ? <DemoInsights analysis={analysis} /> : <EngineeringInsights key={String(analysis)} analysis={analysis} />}</>
}

interface Measurement { requests: number; errors: number; concurrent_users: number; requests_per_second: number;
  average_ms: number; p50_ms: number; p95_ms: number; p99_ms: number; error_rate_percent: number;
  throughput_bytes_per_second: number; duration_seconds: number; profile: string }
interface Run { run_id: string; recorded_at: string; origin: string; metrics: Measurement }
function MeasurementView({ run }: { run: Omit<Run, 'run_id'> }) {
  const m = run.metrics
  const rows = [['Requests', m.requests], ['Errors', m.errors], ['Peak concurrent users', m.concurrent_users],
    ['Requests/second', m.requests_per_second], ['Average latency (ms)', m.average_ms], ['P50 latency (ms)', m.p50_ms],
    ['P95 latency (ms)', m.p95_ms], ['P99 latency (ms)', m.p99_ms], ['Error rate (%)', m.error_rate_percent],
    ['Throughput (response bytes/second)', m.throughput_bytes_per_second], ['Duration (seconds)', m.duration_seconds]] as const
  return <ChartCard title="QualityShop read profile" description={`${formattedDate(run.recorded_at)} · ${displayLabel(run.origin)}`}>
    <DataTable columns={['Measure', 'Observed']}>{rows.map(([name, value]) => <tr key={name}><td>{name}</td><td>{formatNumber(value)}</td></tr>)}</DataTable>
    <p className="section-note">Local smoke load with a maximum of two concurrent users. Latency percentiles describe this sample.</p>
  </ChartCard>
}
export function Performance() {
  const { profile, project } = useWorkspace()
  const [offset, setOffset] = useState(0)
  const recorded = useRead<Omit<Run, 'run_id'>>('/performance/showcase')
  const history = useRead<{ items: Run[]; total: number }>('/performance', { ...scope(project), limit: 15, offset }, !profile.is_demo)
  return <><ModuleTitle title="Performance" description="Measured latency, error rates, and throughput under a bounded local workload."
    action={canWrite(profile) && <Link className="button secondary" to="/dashboard/executions">Open executions</Link>} />
    {!profile.is_demo && <><ReadState query={history}>
      {history.data?.items.length ? history.data.items.map((item) => <div key={item.run_id} className="module-panel"><MeasurementView run={item} /></div>) :
        <EmptyState title="No measured runs in this workspace" message="Queue the approved Performance runner from Executions." />}
    </ReadState><Pagination offset={offset} total={history.data?.total ?? 0} setOffset={setOffset} /></>}
    <h2 className="module-subhead">Published local verification</h2>
    {responseStatus(recorded.error) === 404 ? <EmptyState title="No published result" message="A reviewed local measurement will appear here." /> :
      <ReadState query={recorded}>{recorded.data && <MeasurementView run={recorded.data} />}</ReadState>}
  </>
}

interface Point { timestamp: number; value: number | null }
interface Health { uptime_seconds: number; active_workers: number | null; dependencies: Record<string, boolean>;
  history: Record<string, Point[]> | null; sample_source: string | null }
function MonitoringContents() {
  const query = useRead<Health>('/monitoring/summary')
  const health = query.data
  const measures = [['requests_per_second', 'Requests per second'], ['errors_per_second', 'HTTP 5xx per second'],
    ['p95_seconds', 'P95 latency in seconds'], ['cpu_cores', 'Process CPU cores'], ['memory_bytes', 'Resident memory in bytes']] as const
  return <><ModuleTitle title="Infrastructure Monitoring" description="Current dependency health and recent measurements from the monitored API replica." />
    <ReadState query={query}>{health && <>
      <div className="module-quality-cards"><MetricCard label="API process uptime" value={formatDuration(health.uptime_seconds * 1000)} note="Current process" icon={<Clock3 size={17} />} />
        <MetricCard label="Active workers" value={formatNumber(health.active_workers)} note="Recent PostgreSQL heartbeat" icon={<Activity size={17} />} />
        <MetricCard label="Healthy dependencies" value={String(Object.values(health.dependencies).filter(Boolean).length)}
          note={Object.entries(health.dependencies).map(([k, v]) => `${k}: ${v ? 'reachable' : 'unavailable'}`).join(' · ')} icon={<Database size={17} />} /></div>
      {!health.history ? <EmptyState title="Monitoring history unavailable" message="Enable the private Prometheus profile to collect historic measurements." /> :
        <div className="dashboard-grid breakdowns">{measures.map(([key, title]) => <ChartCard key={key} title={title} description={health.sample_source ?? ''}>
          {health.history?.[key]?.some((item) => item.value !== null) ? <div className="small-chart"><ResponsiveContainer width="100%" height="100%">
            <LineChart data={health.history[key]}><CartesianGrid stroke="var(--border)" /><XAxis dataKey="timestamp" tickFormatter={(value) =>
              new Date(Number(value) * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} tick={{ fontSize: 10 }} />
              <YAxis width={58} tick={{ fontSize: 10 }} /><Tooltip labelFormatter={(value) => new Date(Number(value) * 1000).toLocaleTimeString()} />
              <Line dataKey="value" stroke="#6258ed" strokeWidth={2} dot={false} isAnimationActive={false} /></LineChart>
          </ResponsiveContainer></div> : <EmptyState title="Waiting for data" message="Prometheus has not collected this metric yet." />}
        </ChartCard>)}</div>}
    </>}</ReadState></>
}
export function Monitoring() {
  const { profile } = useWorkspace()
  return canWrite(profile) ? <MonitoringContents /> : <><ModuleTitle title="Infrastructure Monitoring" description="Engineering access required." />
    <EmptyState title="Monitoring is restricted" message="Infrastructure measurements are available to engineers and administrators." /></>
}

export function Reports() {
  const { profile, project } = useWorkspace()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  async function download(kind: string, format: string) {
    setBusy(kind + format)
    setError('')
    try {
      const { data } = await api.get<Blob>(`/reports/${kind}/${format}`, { responseType: 'blob', params: scope(project) })
      const url = URL.createObjectURL(data)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `qualityops-${kind}.${format}`
      anchor.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (cause) { setError(mutationError(cause)) }
    finally { setBusy('') }
  }
  const kinds = ['executions', 'defects', 'data-quality', 'performance', ...(profile.is_demo ? [] : ['readiness'])]
  return <><ModuleTitle title="Reports" description={profile.is_demo ? 'Download published verification summaries.' : 'Download authorized records and a release readiness summary.'} />
    <section className="panel module-panel"><ul className="detail-list">{kinds.map((kind) => <li key={kind}>
      <strong>{displayLabel(kind)}</strong><div className="module-tools">{['csv', 'html'].map((format) =>
        <Button key={format} variant="secondary" disabled={Boolean(busy)} aria-label={`Download ${kind} ${format.toUpperCase()}`}
          onClick={() => void download(kind, format)}>{format.toUpperCase()}</Button>)}</div></li>)}</ul>
      {error && <p className="inline-error" role="alert">{error}</p>}</section></>
}

interface ProjectRow { id: string; name: string; slug: string; description: string | null; status: string }
export function Projects() {
  const { profile } = useWorkspace()
  const [offset, setOffset] = useState(0)
  const [editing, setEditing] = useState<ProjectRow | null | undefined>(undefined)
  const query = usePage<ProjectRow>('/projects', {}, offset)
  const cache = useQueryClient()
  const mutation = useMutation({
    mutationFn: async (data: FormData) => {
      const payload = { name: String(data.get('name')).trim(), description: String(data.get('description')).trim() || null }
      if (editing) await api.patch(`/projects/${editing.id}`, payload)
      else await api.post('/projects', payload)
    },
    onSuccess: async () => {
      setEditing(undefined)
      await Promise.all([cache.invalidateQueries({ queryKey: ['/projects'] }), cache.invalidateQueries({ queryKey: ['projects'] })])
    },
  })
  const admin = profile.role === 'ADMIN' && !profile.is_demo
  return <><ModuleTitle title="Projects" description="Browse projects visible to this account." action={admin &&
    <Button onClick={() => { mutation.reset(); setEditing(null) }}>New project</Button>} />
    {editing !== undefined && <Detail key={editing?.id ?? 'new'} title={editing ? 'Edit project' : 'New project'} close={() => setEditing(undefined)}>
      <form className="module-form" onSubmit={(event) => { event.preventDefault(); mutation.mutate(new FormData(event.currentTarget)) }}>
        <label>Project name<input name="name" required minLength={2} maxLength={120} defaultValue={editing?.name} /></label>
        <label>Description<textarea name="description" maxLength={4000} defaultValue={editing?.description ?? ''} /></label>
        <div><Button type="submit" busy={mutation.isPending}>Save project</Button></div>
        {mutation.isError && <p className="inline-error" role="alert">{mutationError(mutation.error)}</p>}
      </form>
    </Detail>}
    <section className="panel module-panel"><ReadState query={query} empty={!query.data?.items.length}><DataTable columns={['Project', 'Description', 'Status']}>
      {query.data?.items.map((row) => <tr key={row.id}><td>{admin ? <RowButton label={row.name} select={() => { mutation.reset(); setEditing(row) }} /> : row.name}</td>
        <td>{row.description ?? '—'}</td><td><Badge value={row.status} /></td></tr>)}
    </DataTable></ReadState><Pagination offset={offset} total={query.data?.total ?? 0} setOffset={setOffset} /></section></>
}
