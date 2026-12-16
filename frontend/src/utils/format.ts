export function formatNumber(value: number | null) {
  return value === null ? '—' : new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 }).format(value)
}

export function formatDuration(ms: number | null) {
  if (ms === null) return '—'
  if (ms >= 60_000) return `${Math.floor(ms / 60_000)}m ${Math.round((ms % 60_000) / 1000)}s`
  return ms < 1_000 ? `${formatNumber(ms)} ms` : `${formatNumber(ms / 1000)} s`
}

const labels: Record<string, string> = {
  API: 'API', UI: 'Browser', BROWSER: 'Browser', DATABASE: 'Database', DATA_QUALITY: 'Database quality',
  LOW: 'Low', MEDIUM: 'Medium', HIGH: 'High', CRITICAL: 'Critical',
}

export function displayLabel(value: string) {
  return labels[value] ?? value.toLowerCase().replaceAll('_', ' ').replace(/^[a-z]/, (letter) => letter.toUpperCase())
}

export function publicRepository(value?: string) {
  if (!value) return null
  try {
    const url = new URL(value)
    if (url.origin !== 'https://github.com' || url.username || url.password || url.search || url.hash) return null
    return /^\/[\w.-]+\/[\w.-]+\/?$/.test(url.pathname) ? url.href : null
  } catch { return null }
}
