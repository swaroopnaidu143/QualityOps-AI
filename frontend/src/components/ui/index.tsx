import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react'
import { AlertCircle, Inbox, LoaderCircle } from 'lucide-react'
import { displayLabel } from '../../utils/format'

export function Button({ className = '', variant = 'primary', busy, children, disabled, ...props }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'ghost'; busy?: boolean }) {
  return <button {...props} type={props.type ?? 'button'} disabled={disabled || busy} aria-busy={busy}
    className={`button ${variant} ${className}`}>{busy && <LoaderCircle className="animate-spin" size={16} aria-hidden />}{children}</button>
}

export function Input({ label, after, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string; after?: ReactNode }) {
  return <div className="field"><label htmlFor={props.id}>{label}</label>
    <div className="input-shell"><input {...props} />{after}</div></div>
}

export function Badge({ value }: { value: string }) {
  const tone = /^(PASSED|COMPLETED|RESOLVED|CLOSED)$/.test(value) ? 'good'
    : /^(FAILED|ERROR|TIMED_OUT|CRITICAL)$/.test(value) ? 'bad'
      : /^(HIGH|OPEN|REOPENED|QUEUED)$/.test(value) ? 'warn' : 'neutral'
  return <span className={`badge ${tone}`}><span aria-hidden />{displayLabel(value)}</span>
}

export function MetricCard({ label, value, note, icon, tone = 'indigo' }:
  { label: string; value: string; note: string; icon: ReactNode; tone?: string }) {
  return <article className="metric-card"><div className="metric-label">{label}<span className={`metric-icon ${tone}`}>{icon}</span></div>
    <div className="metric-value">{value}</div><p>{note}</p></article>
}

export function ChartCard({ title, description, children, className = '' }:
  { title: string; description: string; children: ReactNode; className?: string }) {
  return <section className={`panel ${className}`}><div className="panel-head"><h2>{title}</h2><p>{description}</p></div>{children}</section>
}

export function DataTable({ columns, children }: { columns: string[]; children: ReactNode }) {
  return <div className="table-scroll" role="region" aria-label="Execution results" tabIndex={0}>
    <table><thead><tr>{columns.map((column) => <th key={column} scope="col">{column}</th>)}</tr></thead><tbody>{children}</tbody></table>
  </div>
}

export function LoadingSkeleton() {
  return <div aria-busy="true" aria-label="Loading workspace" className="skeleton-grid">
    {Array.from({ length: 8 }, (_, index) => <div key={index} className="skeleton" />)}
  </div>
}

export function ErrorState({ title, message, retry }: { title: string; message: string; retry?: () => void }) {
  return <div className="empty error-state" role="alert"><AlertCircle size={22} aria-hidden /><strong>{title}</strong>
    <p>{message}</p>{retry && <Button variant="secondary" onClick={retry}>Try again</Button>}</div>
}

export function EmptyState({ title, message }: { title: string; message: string }) {
  return <div className="empty"><Inbox size={22} aria-hidden /><strong>{title}</strong><p>{message}</p></div>
}
