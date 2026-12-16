import { useState, type FormEvent } from 'react'
import { Navigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { Button, DataTable } from '../components/ui'
import { Detail, ModuleTitle, mutationError, Pagination, ReadState, RowButton, usePage, useWorkspace } from '../features/workspace/shared'

export { TestCases, TestSuites, TestPlans } from '../features/workspace/TestManagement'
export { Executions } from '../features/workspace/Executions'
export { Defects } from '../features/workspace/Defects'
export { DataQuality } from '../features/workspace/Showcase'

interface Account { id: string; full_name: string; email: string; role: string; is_active: boolean }
const roles = ['VIEWER', 'ENGINEER', 'ADMIN']

function AccountForm({ account, close }: { account?: Account; close: () => void }) {
  const { projects } = useWorkspace()
  const cache = useQueryClient()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [projectId, setProjectId] = useState('')

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const formData = new FormData(form)
    setBusy(true)
    setError('')
    try {
      if (account) {
        await api.patch(`/users/${account.id}`, {
          full_name: String(formData.get('name')).trim(), role: formData.get('role'),
          is_active: formData.get('active') === 'on',
        })
      } else {
        const password = String(formData.get('password'))
        formData.delete('password')
        form.querySelector<HTMLInputElement>('input[name=password]')!.value = ''
        await api.post('/users', { full_name: String(formData.get('name')).trim(),
          email: formData.get('email'), role: formData.get('role'), password })
      }
      await cache.invalidateQueries({ queryKey: ['/users'] })
      close()
    } catch (cause) { setError(mutationError(cause)) }
    finally { setBusy(false) }
  }

  async function membership(remove: boolean) {
    if (!account || !projectId) return
    setBusy(true); setError(''); setMessage('')
    try {
      const path = `/users/${account.id}/projects/${projectId}`
      if (remove) await api.delete(path)
      else await api.put(path)
      setMessage(remove ? 'Project access removed.' : 'Project access assigned.')
    } catch (cause) { setError(mutationError(cause)) }
    finally { setBusy(false) }
  }

  return <Detail title={account?.full_name ?? 'Create account'} close={close}>
    <form className="module-form" onSubmit={(event) => void save(event)}>
      <label>Full name<input required name="name" maxLength={160} minLength={2} defaultValue={account?.full_name} /></label>
      {!account && <><label>Email address<input type="email" name="email" required maxLength={254} /></label>
        <label>Initial password<input type="password" name="password" minLength={12} maxLength={128} autoComplete="new-password" required /></label></>}
      <label>Account role<select aria-label="Account role" name="role" defaultValue={account?.role ?? 'VIEWER'}>
        {roles.map((role) => <option key={role}>{role}</option>)}</select></label>
      {account && <label><span><input type="checkbox" name="active" defaultChecked={account.is_active} /> Account active</span></label>}
      <div><Button type="submit" busy={busy}>Save account</Button></div>
    </form>
    {account && <div className="module-tools"><label className="module-filter">Project access<select aria-label="Project access" value={projectId} onChange={(event) => setProjectId(event.target.value)}>
      <option value="">Choose a project</option>{projects.map((project) => <option value={project.id} key={project.id}>{project.name}</option>)}</select></label>
      <Button variant="secondary" disabled={!projectId || busy} onClick={() => void membership(false)}>Assign project</Button>
      <Button variant="secondary" disabled={!projectId || busy} onClick={() => void membership(true)}>Remove access</Button></div>}
    {message && <p role="status" className="section-note">{message}</p>}
    {error && <p role="alert" className="inline-error">{error}</p>}
  </Detail>
}

function UserDirectory() {
  const [offset, setOffset] = useState(0)
  const [editor, setEditor] = useState<Account | null | undefined>(undefined)
  const query = usePage<Account>('/users', {}, offset)
  return <><ModuleTitle title="Administration" description="Manage workspace accounts, roles and project access."
    action={<Button onClick={() => setEditor(null)}>New account</Button>} />
    {editor !== undefined && <AccountForm key={editor?.id ?? 'create'} account={editor ?? undefined} close={() => setEditor(undefined)} />}
    <section className="panel module-panel"><ReadState query={query} empty={!query.data?.items.length}>
      <DataTable columns={['Name', 'Email', 'Role', 'Account status']}>{query.data?.items.map((row) =>
        <tr key={row.id}><td><RowButton label={row.full_name} select={() => setEditor(row)} /></td><td>{row.email}</td>
          <td>{row.role}</td><td>{row.is_active ? 'Active' : 'Inactive'}</td></tr>)}</DataTable>
    </ReadState><Pagination offset={offset} total={query.data?.total ?? 0} setOffset={setOffset} /></section></>
}
export function Administration() {
  const { profile } = useWorkspace()
  return !profile.is_demo && profile.role === 'ADMIN' ? <UserDirectory /> : <Navigate to="/dashboard" replace />
}
