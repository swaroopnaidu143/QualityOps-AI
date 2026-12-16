import { useQuery } from '@tanstack/react-query'
import { publicApi } from '../../api/client'
import { formatNumber } from '../../utils/format'

interface Achievements { verified_on: string; runs: { engine: string; passed: number }[]; source_records: number; rules: number }
const count = (value: number) => formatNumber(value)

export function AchievementsSection() {
  const result = useQuery({
    queryKey: ['public-achievements'],
    queryFn: async ({ signal }) => (await publicApi.get<Achievements>('/showcase/achievements', { signal })).data,
    retry: false,
  })
  if (!result.data) return null
  const data = result.data
  return <section className="landing-wrap achievements" aria-label="Verified engineering results">
    <div><p className="eyebrow"><span />VERIFICATION</p><h2>Engineering results</h2><p>Measured on the controlled local system.</p></div>
    {data.runs.map((run) => <div key={run.engine}><strong>{count(run.passed)}</strong><span>{run.engine} scenarios passed</span></div>)}
    <div><strong>{count(data.rules)}</strong><span>Database quality rules</span></div>
    <div><strong>{count(data.source_records)}</strong><span>Retail records reconciled</span></div>
  </section>
}
