import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer,
  Tooltip, XAxis, YAxis } from 'recharts'
import { ChartCard, EmptyState } from '../ui'
import type { Overview, SeriesPoint } from '../../types/api'
import { displayLabel } from '../../utils/format'

const palette = ['#6258ed', '#0b9676', '#dc4f61', '#ce8728', '#64748b']
const tick = { fill: 'var(--muted)', fontSize: 11 }
const tooltip = { background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8, color: 'var(--text)' }
const dateLabel = (day: string) => new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' })
  .format(new Date(`${day}T00:00:00Z`))

function Bars({ series, title, description, empty }: { series: SeriesPoint[]; title: string; description: string; empty: string }) {
  return <ChartCard title={title} description={description}>
    {!series.length ? <EmptyState title={empty} message="There are no records for this selection." /> :
      <div className="small-chart"><ResponsiveContainer width="100%" height="100%">
        <BarChart data={series.map((point) => ({ ...point, name: displayLabel(point.name) }))} layout="vertical" margin={{ left: 3, right: 15 }}>
          <XAxis type="number" allowDecimals={false} tick={tick} axisLine={false} tickLine={false} />
          <YAxis type="category" dataKey="name" width={100} tick={tick} axisLine={false} tickLine={false} />
          <Tooltip contentStyle={tooltip} cursor={{ fill: 'var(--surface-soft)' }} />
          <Bar isAnimationActive={false} dataKey="value" name="Count" radius={[0, 4, 4, 0]} fill={palette[0]} maxBarSize={16} />
        </BarChart>
      </ResponsiveContainer></div>}
  </ChartCard>
}

export function OverviewCharts({ data }: { data: Overview }) {
  const slices = [{ name: 'Passed', value: data.passed, color: '#079779' },
    { name: 'Failed', value: data.failed, color: '#e15066' }]
  return <>
    <div className="dashboard-grid major-charts">
      <ChartCard title="Execution activity" description="Recorded runs by day (UTC)">
        {!data.trend.length ? <EmptyState title="No executions yet" message="Choose another date range or project." /> :
          <div className="chart-area"><ResponsiveContainer width="100%" height="100%">
            <LineChart data={data.trend} margin={{ left: -15, right: 20, top: 16, bottom: 8 }}>
              <CartesianGrid stroke="var(--border)" strokeDasharray="3 4" vertical={false} />
              <XAxis dataKey="name" tickFormatter={dateLabel} tick={tick} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} domain={[0, 'auto']} tick={tick} axisLine={false} tickLine={false} />
              <Tooltip labelFormatter={(day) => dateLabel(String(day))} contentStyle={tooltip} />
              <Line isAnimationActive={false} dataKey="value" name="Executions" stroke={palette[0]} strokeWidth={2.5} dot={data.trend.length < 10} activeDot={{ r: 5 }} />
            </LineChart></ResponsiveContainer></div>}
      </ChartCard>
      <ChartCard title="Test outcomes" description="Passed and failed assertions">
        {data.passed + data.failed === 0 ? <EmptyState title="No test outcomes" message="Results appear after a run records assertions." /> :
          <div className="outcome-wrap"><div className="donut-wrap"><ResponsiveContainer width="100%" height="100%">
            <PieChart><Tooltip contentStyle={tooltip} /><Pie isAnimationActive={false} data={slices.filter(({ value }) => value > 0)} dataKey="value" nameKey="name"
              innerRadius="69%" outerRadius="94%" stroke="none" startAngle={90} endAngle={-270}>
              {slices.filter(({ value }) => value > 0).map((point) => <Cell key={point.name} fill={point.color} />)}
            </Pie></PieChart></ResponsiveContainer><div className="donut-label"><strong>{data.passed + data.failed}</strong><span>outcomes</span></div></div>
            <div className="chart-legend">{slices.map(({ name, value, color }) => <div key={name}><i style={{ backgroundColor: color }} />{name}<b>{value}</b></div>)}</div>
          </div>}
      </ChartCard>
    </div>
    <div className="dashboard-grid breakdowns">
      <Bars title="Execution status" description="Runs by recorded state" series={data.statuses} empty="No execution statuses" />
      <Bars title="Testing engines" description="Runs grouped by runner" series={data.engines} empty="No engine activity" />
      {!data.synthetic && <Bars title="Defects by severity" description="Open, reopened and investigating" series={data.severities} empty="No open defects" />}
    </div>
  </>
}
