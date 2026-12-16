import { useState, type FormEvent } from 'react'
import { ArrowLeft, ArrowRight, Eye, EyeOff, ShieldCheck } from 'lucide-react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { authError } from '../api/client'
import { Brand } from '../components/layout/Brand'
import { Button, Input } from '../components/ui'
import { DemoButton } from '../features/auth/DemoButton'
import { useAuth } from '../hooks/useAuth'
import { auth } from '../services/auth'

export default function Login() {
  const { profile, message } = useAuth()
  const navigate = useNavigate()
  const [visibility, setVisibility] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setBusy(true)
    const form = event.currentTarget
    const data = new FormData(form)
    try {
      await auth.login(String(data.get('email')).trim(), String(data.get('password')))
      form.reset()
      navigate('/dashboard', { replace: true })
    } catch (cause) { setError(authError(cause)) }
    finally { setBusy(false) }
  }

  if (profile && !profile.is_demo) return <Navigate to="/dashboard" replace />

  return <main className="login-page">
    <aside className="login-side"><Brand /><div><ShieldCheck size={38} /><h2>See the quality of your release.</h2>
      <p>Review test outcomes, execution history, and defect evidence in one workspace.</p></div>
      <Link to="/"><ArrowLeft size={16} /> Back to homepage</Link></aside>
    <section className="login-main"><div className="login-card">
      <div className="mobile-login-brand"><Brand /><Link to="/">Back to homepage</Link></div>
      <p className="eyebrow"><span /> WORKSPACE ACCESS</p><h1>Sign in</h1><p>Use your QualityOps account to open your workspace.</p>
      <form onSubmit={signIn}>
        <Input id="email" name="email" label="Email address" type="email" placeholder="name@company.com" autoComplete="username" required maxLength={254} />
        <Input id="password" name="password" label="Password" type={visibility ? 'text' : 'password'} placeholder="Enter your password"
          autoComplete="current-password" required maxLength={256} after={<button className="input-action" type="button"
            aria-label={visibility ? 'Hide password' : 'Show password'} onClick={() => setVisibility(!visibility)}>{visibility ? <EyeOff size={19} /> : <Eye size={19} />}</button>} />
        {(error || message) && <p className="inline-error" role="alert">{error || message}</p>}
        <Button type="submit" busy={busy}>Sign In {!busy && <ArrowRight size={17} />}</Button>
      </form>
      <div className="login-demo"><span>Just looking around?</span><DemoButton secondary /></div>
    </div></section>
  </main>
}
