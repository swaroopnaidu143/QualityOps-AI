import { useState, type FormEvent } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../../api/client'
import { Badge, Button, DataTable, EmptyState } from '../../components/ui'
import { Select, Detail, ModuleTitle, Pagination, ReadState, RowButton, canWrite, formattedDate, mutationError, scope, usePage, useRead, useWorkspace } from './shared'
import { displayLabel } from '../../utils/format'

interface Step { action: string; expected?: string | null }
interface Case {
  id: string; project_id: string; title: string; description: string | null; preconditions: string | null;
  expected_result: string; steps: Step[]; priority: string; test_type: string; automation_type: string;
  status: string; version: number; requirement_reference: string | null
}
interface Version { version: number; snapshot: Omit<Case, 'id' | 'project_id'>; recorded_at: string }
interface Collection { id: string; name: string; status: string; description: string | null; start_date?: string; end_date?: string; updated_at: string }
interface LinkItem { id: string; title?: string; name?: string; status: string }

const priorities = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
const statuses = ['DRAFT', 'ACTIVE', 'ARCHIVED']
const categories = ['POSITIVE', 'NEGATIVE', 'BOUNDARY', 'SMOKE', 'SANITY', 'REGRESSION']
const engines = ['MANUAL', 'API', 'UI', 'DATABASE', 'PERFORMANCE']

function CaseSpec({ value }: { value: Version['snapshot'] }) {
  return <div className="case-spec">
    <p>{value.description || 'No description recorded.'}</p>
    {value.preconditions && <p><strong>Preconditions:</strong> {value.preconditions}</p>}
    <h3>Steps</h3><ol>{value.steps.map((step, index) => <li key={index}>{step.action}
      {step.expected && <small>Expected: {step.expected}</small>}</li>)}</ol>
    <h3>Expected result</h3><p>{value.expected_result}</p>
    {value.requirement_reference && <p><strong>Requirement:</strong> {value.requirement_reference}</p>}
  </div>
}
function CaseDetails({ id, close, edit }: { id: string; close: () => void; edit?: (row: Case) => void }) {
  const [offset, setOffset] = useState(0)
  const query = useRead<Case>(`/test-cases/${id}`)
  const history = usePage<Version>(`/test-cases/${id}/versions`, {}, offset)
  const row = query.data
  return <Detail title={row?.title ?? 'Test case details'} close={close}
    action={edit && row && <Button variant="secondary" onClick={() => edit(row)}>Edit case</Button>}>
    <ReadState query={query}>{row && <>
      <div className="module-badges"><Badge value={row.status} /><Badge value={row.priority} /><span>Version {row.version} · {displayLabel(row.automation_type)}</span></div>
      <CaseSpec value={row} />
      <h3 className="module-subhead">Version history</h3>
      <ReadState query={history}>
        {!history.data?.items.length && <p className="section-note">No prior versions. This is version {row.version}.</p>}
        {history.data?.items.map((version) => <details className="module-history" key={version.version}>
          <summary>Version {version.version} · {formattedDate(version.recorded_at)} · {version.snapshot.title}</summary>
          <CaseSpec value={version.snapshot} />
        </details>)}
      </ReadState>
      <Pagination offset={offset} total={history.data?.total ?? 0} setOffset={setOffset} />
    </>}</ReadState>
  </Detail>
}
function CaseEditor({ row, close, saved }: { row: Case | null; close: () => void; saved: (id: string) => void }) {
  const { projects, project } = useWorkspace()
  const [steps, setSteps] = useState<Step[]>(row?.steps ?? [{ action: '', expected: '' }])
  const [message, setMessage] = useState('')
  const cache = useQueryClient()
  const mutation = useMutation({
    mutationFn: async (payload: object) => (row ? await api.patch<Case>(`/test-cases/${row.id}`, payload) : await api.post<Case>('/test-cases', payload)).data,
    onSuccess: async (record) => {
      await cache.invalidateQueries({ predicate: ({ queryKey }) => typeof queryKey[0] === 'string' && queryKey[0].startsWith('/test-cases') })
      await cache.invalidateQueries({ queryKey: ['overview'] })
      saved(record.id)
    },
    onError: (error) => setMessage(mutationError(error)),
  })

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const value = (name: string) => String(data.get(name) ?? '').trim()
    const title = value('title')
    const expected = value('expected_result')
    const parsedSteps = steps.map((step) => ({ action: step.action.trim(), expected: step.expected?.trim() || null }))
    if (title.length < 2 || !expected || parsedSteps.some((step) => !step.action)) {
      setMessage('Enter a title, at least one action, and an expected result.')
      return
    }
    setMessage('')
    mutation.mutate({
      ...(!row ? { project_id: value('project') } : {}), title, expected_result: expected, steps: parsedSteps,
      description: value('description') || null, preconditions: value('preconditions') || null,
      requirement_reference: value('requirement_reference') || null, priority: value('priority'),
      test_type: value('test_type'), automation_type: value('automation_type'), status: value('status'),
    })
  }

  return <Detail title={row ? 'Edit test case' : 'New test case'} close={close}><form onSubmit={submit} className="module-form">
    {!row && <label>Project<select name="project" required defaultValue={project || ''}><option value="" disabled>Choose a project</option>
      {projects.map((entry) => <option key={entry.id} value={entry.id}>{entry.name}</option>)}</select></label>}
    <label>Title<input name="title" required minLength={2} maxLength={240} defaultValue={row?.title} /></label>
    <label>Description<textarea name="description" maxLength={8000} defaultValue={row?.description ?? ''} /></label>
    <label>Preconditions<textarea name="preconditions" maxLength={4000} defaultValue={row?.preconditions ?? ''} /></label>
    <div className="module-form-grid">
      {[['priority', 'Priority', priorities, row?.priority ?? 'MEDIUM'], ['test_type', 'Category', categories, row?.test_type ?? 'POSITIVE'],
        ['automation_type', 'Engine', engines, row?.automation_type ?? 'MANUAL'], ['status', 'Status', statuses, row?.status ?? 'DRAFT']].map(([name, label, values, initial]) =>
        <label key={String(name)}>{label}<select name={String(name)} defaultValue={String(initial)}>
          {(values as string[]).map((choice) => <option value={choice} key={choice}>{displayLabel(choice)}</option>)}</select></label>)}
    </div>
    <label>Requirement reference<input name="requirement_reference" maxLength={160} defaultValue={row?.requirement_reference ?? ''} /></label>
    <fieldset className="module-steps"><legend>Steps</legend>
      {steps.map((step, index) => <div key={index} className="module-step">
        <label>Action {index + 1}<input required maxLength={2000} value={step.action}
          onChange={(event) => setSteps(steps.map((entry, i) => i === index ? { ...entry, action: event.target.value } : entry))} /></label>
        <label>Step {index + 1} expected result<input maxLength={2000} value={step.expected ?? ''}
          onChange={(event) => setSteps(steps.map((entry, i) => i === index ? { ...entry, expected: event.target.value } : entry))} /></label>
        {steps.length > 1 && <Button variant="secondary" onClick={() => setSteps(steps.filter((_, i) => i !== index))}>Remove step {index + 1}</Button>}
      </div>)}
      <Button variant="secondary" disabled={steps.length >= 100} onClick={() => setSteps([...steps, { action: '' }])}>Add step</Button>
    </fieldset>
    <label>Expected result<textarea name="expected_result" required maxLength={4000} defaultValue={row?.expected_result} /></label>
    {message && <p className="inline-error" role="alert">{message}</p>}
    <div><Button type="submit" busy={mutation.isPending}>Save test case</Button></div>
  </form></Detail>
}
export function TestCases() {
  const { project, projects, profile } = useWorkspace()
  const [search, setSearch] = useState('')
  const [term, setTerm] = useState('')
  const [priority, setPriority] = useState('')
  const [status, setStatus] = useState('')
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState('')
  const [editor, setEditor] = useState<Case | null | undefined>(undefined)
  const writable = canWrite(profile)
  const query = usePage<Case>('/test-cases', { ...scope(project), search: term || undefined, priority: priority || undefined, status: status || undefined }, offset)
  return <>
    <ModuleTitle title="Test Cases" description="Browse test specifications and their revision history."
      action={writable && <Button disabled={!projects.length} onClick={() => setEditor(null)}>New test case</Button>} />
    {editor !== undefined && <CaseEditor key={editor?.id ?? 'create'} row={editor} close={() => setEditor(undefined)} saved={(id) => {
      setEditor(undefined); setSelected(id); setOffset(0)
    }} />}
    {selected && editor === undefined && <CaseDetails key={selected} id={selected} close={() => setSelected('')} edit={writable ? setEditor : undefined} />}
    <section className="panel module-panel">
      <form className="module-tools" onSubmit={(event) => { event.preventDefault(); setTerm(search.trim()); setOffset(0) }}>
        <label className="module-filter">Search cases<input value={search} maxLength={200} onChange={(event) => setSearch(event.target.value)} placeholder="Title or description" /></label>
        <Button variant="secondary" type="submit">Search</Button>
        <Select all="All priorities" label="Priority" value={priority} values={priorities} onChange={(value) => { setPriority(value); setOffset(0) }} />
        <Select all="All statuses" label="Status" value={status} values={statuses} onChange={(value) => { setStatus(value); setOffset(0) }} />
      </form>
      <ReadState query={query} empty={!query.data?.items.length}><DataTable columns={['Test case', 'Priority', 'Category', 'Status', 'Version']}>
        {query.data?.items.map((row) => <tr key={row.id}>
          <td><RowButton label={row.title} select={() => { setSelected(row.id); setEditor(undefined) }} /></td>
          <td><Badge value={row.priority} /></td><td>{displayLabel(row.test_type)}</td><td><Badge value={row.status} /></td><td>{row.version}</td>
        </tr>)}
      </DataTable></ReadState>
      <Pagination offset={offset} total={query.data?.total ?? 0} setOffset={setOffset} />
    </section>
  </>
}
function CollectionDetails({ path, id, plans, close }: { path: string; id: string; plans: boolean; close: () => void }) {
  const row = useRead<Collection>(`${path}/${id}`)
  const links = useRead<{ items: LinkItem[] }>(`${path}/${id}/${plans ? 'suites' : 'cases'}`)
  return <Detail title={row.data?.name ?? 'Details'} close={close}><ReadState query={row}>
    <div className="case-spec"><p>{row.data?.description ?? 'No description recorded.'}</p>
      {plans && <p>{row.data?.start_date ?? 'No start date'} to {row.data?.end_date ?? 'No end date'}</p>}</div>
    <h3 className="module-subhead">{plans ? 'Included suites' : 'Included cases'}</h3>
    <ReadState query={links}>
      {links.data?.items.length ? <ul className="detail-list">{links.data.items.map((item) =>
        <li key={item.id}><strong>{item.title ?? item.name}</strong><Badge value={item.status} /></li>)}</ul>
        : <EmptyState title="No linked items" message="This collection does not have assigned items yet." />}
    </ReadState>
  </ReadState></Detail>
}
function Collections({ plans }: { plans: boolean }) {
  const { project } = useWorkspace()
  const [offset, setOffset] = useState(0)
  const [id, setId] = useState('')
  const path = plans ? '/test-plans' : '/test-suites'
  const query = usePage<Collection>(path, scope(project), offset)
  return <>
    <ModuleTitle title={plans ? 'Test Plans' : 'Test Suites'} description={plans ? 'Browse release plans and their included suites.' : 'Review the test cases grouped into each suite.'} />
    {id && <CollectionDetails key={id} path={path} id={id} plans={plans} close={() => setId('')} />}
    <section className="panel module-panel"><ReadState query={query} empty={!query.data?.items.length}>
      <DataTable columns={[plans ? 'Plan' : 'Suite', 'Status', 'Updated']}>{query.data?.items.map((row) => <tr key={row.id}>
        <td><RowButton label={row.name} select={() => setId(row.id)} /></td><td><Badge value={row.status} /></td><td>{formattedDate(row.updated_at)}</td>
      </tr>)}</DataTable></ReadState><Pagination offset={offset} total={query.data?.total ?? 0} setOffset={setOffset} /></section>
  </>
}
export const TestSuites = () => <Collections plans={false} />
export const TestPlans = () => <Collections plans />
