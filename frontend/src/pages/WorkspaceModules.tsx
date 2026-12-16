import { useState } from 'react'
import { Navigate } from 'react-router-dom'
import { DataTable } from '../components/ui'
import { ModuleTitle, Pagination, ReadState, usePage, useWorkspace } from '../features/workspace/shared'

export { TestCases, TestSuites, TestPlans } from '../features/workspace/TestManagement'
export { Executions } from '../features/workspace/Executions'
export { Defects } from '../features/workspace/Defects'
export { DataQuality } from '../features/workspace/Showcase'

interface Account { id: string; full_name: string; email: string; role: string; is_active: boolean }
function UserDirectory() {
  const [offset, setOffset] = useState(0)
  const query = usePage<Account>('/users', {}, offset)
  return <><ModuleTitle title="Administration" description="Review workspace accounts and assigned roles." />
    <section className="panel module-panel"><ReadState query={query} empty={!query.data?.items.length}>
      <DataTable columns={['Name', 'Email', 'Role', 'Account status']}>{query.data?.items.map((row) =>
        <tr key={row.id}><td>{row.full_name}</td><td>{row.email}</td><td>{row.role}</td><td>{row.is_active ? 'Active' : 'Inactive'}</td></tr>)}</DataTable>
    </ReadState><Pagination offset={offset} total={query.data?.total ?? 0} setOffset={setOffset} /></section></>
}
export function Administration() {
  const { profile } = useWorkspace()
  return !profile.is_demo && profile.role === 'ADMIN' ? <UserDirectory /> : <Navigate to="/dashboard" replace />
}
