import { useState } from 'react'
import { ArrowRight } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { authError } from '../../api/client'
import { Button } from '../../components/ui'
import { useAuth } from '../../hooks/useAuth'
import { auth } from '../../services/auth'

export function DemoButton({ className = '', secondary = false }: { className?: string; secondary?: boolean }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const { profile, phase } = useAuth()
  const navigate = useNavigate()

  async function start() {
    setBusy(true)
    setError('')
    try {
      if (!profile) await auth.demo()
      navigate('/dashboard')
    } catch (cause) { setError(authError(cause, true)) }
    finally { setBusy(false) }
  }

  return <div className="demo-action">
    <Button className={className} variant={secondary ? 'secondary' : 'primary'} onClick={start} busy={busy} disabled={phase === 'loading'}>
      {profile ? 'Open Workspace' : 'Explore Live Demo'}{!busy && <ArrowRight size={17} />}
    </Button>
    {error && <p className="inline-error" role="alert">{error}</p>}
  </div>
}
