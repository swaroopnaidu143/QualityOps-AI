import { useEffect, useState } from 'react'
import { Download, Image, FileText } from 'lucide-react'
import { api } from '../../api/client'
import { Button, EmptyState } from '../../components/ui'
import { displayLabel } from '../../utils/format'
import { mutationError, ReadState, useRead } from './shared'

interface Artifact { id: string; kind: string; size_bytes: number }
const PNG = '137,80,78,71,13,10,26,10'
const previewText = (text: string) => text.replace(/bearer\s+[\w.-]+|(?:password|token|secret|cookie)\s*[=:]\s*[^\s,;]+/gi, '[redacted]')
export function Evidence({ jobId, only }: { jobId: string; only?: string[] }) {
  const query = useRead<{ items: Artifact[] }>(`/executions/${jobId}/artifacts`, { limit: 100 })
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [preview, setPreview] = useState<{ image?: string; text?: string } | null>(null)
  const previewUrl = preview?.image
  useEffect(() => () => { if (previewUrl) URL.revokeObjectURL(previewUrl) }, [previewUrl])

  async function open(artifact: Artifact) {
    setPending(true)
    setError('')
    try {
      const { data } = await api.get<Blob>(`/executions/${jobId}/artifacts/${artifact.id}`, { responseType: 'blob' })
      if (artifact.kind === 'SCREENSHOT') {
        const magic = new Uint8Array(await data.slice(0, 8).arrayBuffer()).join(',')
        if (magic !== PNG) throw new Error('Unexpected screenshot format')
        setPreview({ image: URL.createObjectURL(new Blob([data], { type: 'image/png' })) })
      } else if (['REPORT', 'LOG'].includes(artifact.kind)) {
        setPreview({ text: previewText(await data.slice(0, 32000).text()) })
      } else {
        const link = document.createElement('a')
        const url = URL.createObjectURL(new Blob([data], { type: 'application/octet-stream' }))
        link.href = url
        link.download = `execution-evidence-${artifact.id}.${artifact.kind === 'TRACE' ? 'zip' : 'bin'}`
        link.click()
        window.setTimeout(() => URL.revokeObjectURL(url), 1000)
      }
    } catch (cause) { setError(mutationError(cause)) }
    finally { setPending(false) }
  }

  const entries = query.data?.items.filter((entry) => !only || only.includes(entry.id)) ?? []
  return <div className="module-evidence"><h3>Evidence</h3><ReadState query={query}>
    {entries.length ? <ul className="detail-list">{entries.map((entry) => <li key={entry.id}>
      <span>{displayLabel(entry.kind)} · {Math.ceil(entry.size_bytes / 1024)} KB</span><Button variant="secondary" disabled={pending} onClick={() => void open(entry)}>
        {entry.kind === 'SCREENSHOT' ? <Image size={15} /> : entry.kind === 'TRACE' ? <Download size={15} /> : <FileText size={15} />}
        {entry.kind === 'TRACE' ? 'Download trace' : `View ${entry.kind.toLowerCase()}`}</Button></li>)}</ul>
      : <EmptyState title="No evidence attached" message="Artifacts will appear here when this run provides them." />}
  </ReadState>
  {error && <p className="inline-error" role="alert">{error}</p>}
  {preview && <div className="evidence-preview"><Button variant="ghost" onClick={() => setPreview(null)}>Close preview</Button>
    {preview.image ? <img src={preview.image} alt="Sanitized execution screenshot" /> : <pre>{preview.text}</pre>}</div>}
  </div>
}
