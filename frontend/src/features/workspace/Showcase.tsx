import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Database, FileCheck2, GitPullRequest, ShieldCheck } from 'lucide-react'
import { ChartCard, DataTable, MetricCard } from '../../components/ui'
import { formatDuration, formatNumber } from '../../utils/format'
import { formattedDate, ModuleTitle, ReadState, useRead } from './shared'

interface VerificationRun { engine: string; checkpoint: string; recorded_at: string; passed: number; failed: number;
  skipped: number; errors: number; duration_seconds: number }
interface Showcase { verified_on: string; runs: VerificationRun[]; checkout_example: { expected: string; observed: string; corrected: string } }
interface Quality { dataset: string; verified_on: string; source_records: number; rules: number; duplicate_groups: number;
  duplicate_rows: number; missing_customer_ids: number; product_identifier_anomalies: number; negative_unit_prices: number }
const count = (value: number) => formatNumber(value)

export function DataQuality() {
  const query = useRead<Quality>('/showcase/data-quality')
  return <><ModuleTitle title="Data Quality" description="A published snapshot of the verified Online Retail import and validation run." />
    <ReadState query={query}>{query.data && <QualityDetails data={query.data} />}</ReadState></>
}
function QualityDetails({ data }: { data: Quality }) {
  const findings = [
    ['Duplicate candidate groups', data.duplicate_groups, 'Rows grouped by the duplicate matching rule.'],
    ['Extra duplicate candidate rows', data.duplicate_rows, 'Matching records beyond the first row in each group.'],
    ['Missing customer IDs', data.missing_customer_ids, 'Historical records without a customer identifier.'],
    ['Product identifier anomalies', data.product_identifier_anomalies, 'Product codes outside the expected format.'],
    ['Negative unit prices', data.negative_unit_prices, 'Historical records flagged by the price rule.'],
  ] as const
  return <>
    <div className="module-quality-cards">
      <MetricCard label="Source records" value={count(data.source_records)} note={data.dataset} icon={<Database size={17} />} />
      <MetricCard label="Database quality rules" value={count(data.rules)} note="Recorded evaluation" icon={<FileCheck2 size={17} />} />
      <MetricCard label="Duplicate candidate groups" value={count(data.duplicate_groups)} note="Historical findings" icon={<GitPullRequest size={17} />} />
    </div>
    <ChartCard title="Historical data findings" description={`Published verification snapshot · ${formattedDate(data.verified_on + 'T12:00:00Z')}`}>
      <DataTable columns={['Finding', 'Count', 'Interpretation']}>{findings.map(([name, value, context]) => <tr key={name}>
        <td>{name}</td><td>{count(value)}</td><td>{context}</td></tr>)}</DataTable>
      <p className="section-note">Source: Chen, D., UCI Online Retail. DOI 10.24432/C5BW33. Candidate duplicates were preserved.</p>
    </ChartCard>
  </>
}
export function DemoExecutions() {
  const query = useRead<Showcase>('/showcase/demo')
  return <ReadState query={query}>{query.data && <ChartCard title="Verified execution examples" description="Published aggregate copies of recorded local verification runs.">
    <div className="showcase-chart"><ResponsiveContainer width="100%" height="100%">
      <BarChart data={query.data.runs.map((row) => ({ ...row, label: `${row.engine} · ${row.checkpoint.split(' ')[0]}` }))}>
        <CartesianGrid vertical={false} stroke="var(--border)" /><XAxis dataKey="label" height={43} interval={0} tick={{ fontSize: 11, fill: 'var(--muted)' }} />
        <YAxis allowDecimals={false} width={34} tick={{ fontSize: 11, fill: 'var(--muted)' }} />
        <Tooltip contentStyle={{ background: 'var(--surface)', border: '1px solid var(--border)' }} />
        <Bar dataKey="passed" name="Passed" stackId="run" fill="#079779" isAnimationActive={false} />
        <Bar dataKey="failed" name="Failed" stackId="run" fill="#cf4760" isAnimationActive={false} />
      </BarChart></ResponsiveContainer></div>
    <DataTable columns={['Engine', 'Checkpoint', 'Passed', 'Failed', 'Skipped', 'Errors', 'Duration']}>{query.data.runs.map((row) =>
      <tr key={row.engine + row.checkpoint}><td>{row.engine}</td><td>{row.checkpoint}</td><td>{row.passed}</td><td>{row.failed}</td>
        <td>{row.skipped}</td><td>{row.errors}</td><td>{formatDuration(row.duration_seconds * 1000)}</td></tr>)}</DataTable>
    <p className="section-note">Earlier failures are recorded verification outcomes. They include test-harness corrections.</p>
  </ChartCard>}</ReadState>
}
export function DemoDefects() {
  const query = useRead<Showcase>('/showcase/demo')
  return <ReadState query={query}>{query.data && <ChartCard title="Checkout total mismatch" description="Recorded outcome from a controlled defect reproduction.">
    <div className="module-quality-cards"><MetricCard label="Expected total" value={`$${query.data.checkout_example.expected}`} note="20% coupon applied" icon={<ShieldCheck size={17} />} />
      <MetricCard label="Observed with defect" value={`$${query.data.checkout_example.observed}`} note="Intentional test fixture failure" icon={<GitPullRequest size={17} />} tone="red" />
      <MetricCard label="Observed after correction" value={`$${query.data.checkout_example.corrected}`} note="Corrected scenario passed" icon={<FileCheck2 size={17} />} tone="green" /></div>
    <p className="section-note">The test applied a discount to a $1,000 subtotal. It detected the incorrect total and passed against the corrected implementation. No customer or payment records are included.</p>
  </ChartCard>}</ReadState>
}
