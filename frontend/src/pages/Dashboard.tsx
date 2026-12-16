import { useEffect, useRef, useState } from 'react'
import { Activity, AlertTriangle, Bug, CheckCircle2, CircleGauge, Clock3, Database, ListChecks,
  Play, ShieldCheck, XCircle } from 'lucide-react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { OverviewCharts } from '../components/charts/OverviewCharts'
import { Header } from '../components/layout/Header'
import { Sidebar } from '../components/layout/Sidebar'
import { Badge, ChartCard, DataTable, EmptyState, ErrorState, LoadingSkeleton, MetricCard } from '../components/ui'
import { useOverview, useProjects } from '../features/dashboard/data'
import { useAuth } from '../hooks/useAuth'
import { useToast } from '../hooks/toasts'
import { auth } from '../services/auth'
import { displayLabel, formatDuration, formatNumber } from '../utils/format'
import { queryClient } from '../services/query'
import type { Overview, Project } from '../types/api'

const dateFormat = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
const timeFormat = new Intl.DateTimeFormat('en-US', { hour: 'numeric', minute: '2-digit' })

function DashboardContent({ data, projects }: { data: Overview; projects: Project[] }) {
  const titleFor = (id: string) => projects.find((project) => project.id === id)?.name ?? 'Project'
  const hidden = data.synthetic ? 'Unavailable in demo' : 'Within selected scope'
  const metrics = [
    { label: 'Total test cases', value: formatNumber(data.test_cases), note: 'Current project inventory', icon: <ListChecks size={17} /> },
    { label: 'Total executions', value: formatNumber(data.executions), note: data.synthetic ? 'Synthetic sample runs' : 'Recorded executions', icon: <Play size={16} /> },
    { label: 'Passed tests', value: formatNumber(data.passed), note: 'Recorded pass outcomes', icon: <CheckCircle2 size={17} />, tone: 'green' },
    { label: 'Failed tests', value: formatNumber(data.failed), note: 'Recorded failure outcomes', icon: <XCircle size={17} />, tone: 'red' },
    { label: 'Pass percentage', value: data.pass_percentage === null ? '—' : `${formatNumber(data.pass_percentage)}%`,
      note: data.pass_percentage === null ? 'No eligible results' : 'Excludes skipped results', icon: <CircleGauge size={17} />, tone: 'green' },
    { label: 'Open defects', value: formatNumber(data.open_defects), note: hidden, icon: <Bug size={17} />, tone: 'amber' },
    { label: 'Critical defects', value: formatNumber(data.critical_defects), note: hidden, icon: <AlertTriangle size={17} />, tone: 'red' },
    { label: 'Active workers', value: formatNumber(data.active_workers), note: data.active_workers === null ? 'Restricted data' : 'Workspace-wide heartbeat', icon: <Activity size={17} /> },
    { label: 'Avg. execution duration', value: formatDuration(data.average_duration_ms), note: data.average_duration_ms === null ? 'No measured duration' : 'Runs with measured duration', icon: <Clock3 size={17} /> },
  ]
  return <>
    <section aria-label="Key performance indicators" className="metrics-grid">{metrics.map((metric) => <MetricCard key={metric.label} {...metric} />)}</section>
    <OverviewCharts data={data} />
    <div className="dashboard-grid major-charts">
      <ChartCard title="Recent executions" description={data.synthetic ? 'Synthetic example history' : 'Latest authorized runs in this selection'}>
        {data.recent_executions.length ? <DataTable columns={['Project', 'Engine', 'Status', 'Recorded', 'Duration']}>
          {data.recent_executions.map((row) => <tr key={row.id}><td data-label="Project">{titleFor(row.project_id)}</td><td data-label="Engine">{displayLabel(row.engine)}</td>
            <td data-label="Status"><Badge value={row.status} /></td><td data-label="Recorded">{dateFormat.format(new Date(row.created_at))}</td><td data-label="Duration">{formatDuration(row.duration_ms)}</td></tr>)}
        </DataTable> : <EmptyState title="No recent executions" message="No runs match the current selection." />}
      </ChartCard>
      <ChartCard title="Recent defects" description="Latest issues within your project access">
        {data.recent_defects.length ? <ul className="detail-list">{data.recent_defects.map((row) => <li key={row.id}>
          <div><strong>{row.title}</strong><small>{displayLabel(row.status)} · {row.occurrence_count} occurrences</small></div><Badge value={row.severity} />
        </li>)}</ul> : <EmptyState title={data.synthetic ? 'Defects unavailable in demo' : 'No recent defects'}
          message={data.synthetic ? 'Operational defect records are restricted.' : 'No defect records match this selection.'} />}
      </ChartCard>
    </div>
    <div className="dashboard-grid supporting-grid">
      <ChartCard title="Worker status" description="Live workspace heartbeat">
        {data.active_workers === null ? <EmptyState title="Worker data restricted" message="Worker infrastructure is available to engineers and administrators." />
          : data.worker_queues.length ? <ul className="detail-list">{data.worker_queues.map((queue) => <li key={queue.name}>
            <strong><Activity size={16} /> {queue.name}</strong><span>{queue.value} active</span></li>)}</ul>
            : <EmptyState title="No active workers" message="No worker has checked in within the last 15 seconds." />}
      </ChartCard>
      <ChartCard title="Data quality overview" description="Database check outcomes from recorded runs">
        {data.data_quality ? <ul className="detail-list"><li><strong><Database size={16} /> Recorded checks</strong><span>{data.data_quality.checks}</span></li>
          <li><strong><AlertTriangle size={16} /> Flagged checks</strong><span>{data.data_quality.flagged}</span></li></ul>
          : <EmptyState title="No recorded database checks" message={data.synthetic ? 'Sample history does not include database checks.' : 'No database results match this selection.'} />}
      </ChartCard>
    </div>
  </>
}

export default function Dashboard() {
  const { profile } = useAuth()
  const [projectId, setProject] = useState('')
  const [days, setDays] = useState('30')
  const [collapsed, setCollapsed] = useState(false)
  const [leaving, setLeaving] = useState(false)
  const drawer = useRef<HTMLDialogElement>(null)
  const toast = useToast()
  const navigate = useNavigate()
  const location = useLocation()
  const isOverview = location.pathname.replace(/\/$/, '') === '/dashboard'
  const projects = useProjects()
  const available = projects.data?.items ?? []
  const project = profile?.is_demo ? available[0]?.id ?? '' : projectId
  const overview = useOverview(project, days, Boolean(profile) && projects.isSuccess && isOverview)
  const retry = () => { void (projects.isError ? projects.refetch() : overview.refetch()) }

  async function refresh() {
    if (!isOverview) {
      try { await queryClient.refetchQueries({ type: 'active' }, { throwOnError: true }); toast('Workspace refreshed.') }
      catch { toast('Refresh failed. Try again.') }
      return
    }
    const [projectsResult, result] = await Promise.all([projects.refetch(), overview.refetch()])
    toast(projectsResult.isError || result.isError ? 'Refresh failed. Try again.' : 'Dashboard refreshed.')
  }

  async function exit() {
    setLeaving(true)
    drawer.current?.close()
    const done = await auth.logout()
    toast(done ? (profile?.is_demo ? 'Demo session ended.' : 'Signed out.') : 'Session cleared in this tab. Server sign-out could not be confirmed.')
    navigate(profile?.is_demo ? '/' : '/login', { replace: true })
  }

  useEffect(() => { document.title = 'Overview · QualityOps AI' }, [])
  if (!profile) return null
  return <div className="workspace">
    <a href="#overview" className="skip-link">Skip to dashboard</a>
    <Sidebar collapsed={collapsed} mobile={false} toggle={() => setCollapsed(!collapsed)} close={() => {}}
      profile={profile} exit={exit} busy={leaving} />
    <dialog aria-label="Workspace navigation" ref={drawer} className="mobile-drawer" onClick={(event) => {
      if (event.target === event.currentTarget) drawer.current?.close()
    }}><Sidebar collapsed={false} mobile toggle={() => {}} close={() => drawer.current?.close()}
      profile={profile} exit={exit} busy={leaving} /></dialog>
    <div className="workspace-main">
      <Header profile={profile} projects={available} project={project} selectProject={setProject}
        openNavigation={() => drawer.current?.showModal()} refresh={refresh}
        refreshing={projects.isFetching || overview.isFetching} logout={exit} leaving={leaving} />
      <main className="dashboard-content" id="overview">
        {profile.is_demo && <div className="demo-banner"><ShieldCheck size={18} /><div><strong>Demo Workspace - Read-only access</strong>
          <span> Overview charts use synthetic samples. Verified examples are labeled separately.</span></div></div>}
        {isOverview ? <><div className="dashboard-heading"><div><p className="eyebrow"><span /> {profile.is_demo ? 'DEMO WORKSPACE' : `${profile.role} WORKSPACE`}</p>
          <h1>Quality overview</h1><p>Test results, defects, and execution health for your workspace.</p></div>
          <div className="dashboard-filters"><label htmlFor="date-range">Date range</label><select id="date-range" value={days} onChange={(event) => setDays(event.target.value)}>
            <option value="7">Last 7 days</option><option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="">All time</option>
          </select><small>{overview.dataUpdatedAt ? `Refreshed ${timeFormat.format(overview.dataUpdatedAt)}` : 'Awaiting data'}</small></div></div>
        {projects.isError || overview.isError ? <ErrorState title="Unable to load the workspace" message="Check the backend connection and try refreshing." retry={retry} />
          : overview.data ? <DashboardContent data={overview.data} projects={available} /> : <LoadingSkeleton />}</> : <Outlet key={project} context={{ profile, project, projects: available }} />}
      </main>
    </div>
  </div>
}
