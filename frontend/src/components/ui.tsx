import type { UseQueryResult } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import type { Language, Qualification } from '../api'
import { LANGUAGES, QUALIFICATION } from '../format'
import { Icon } from './Icon'

export function Page({ title, sub, children, actions }: { title: string; sub?: ReactNode; children: ReactNode; actions?: ReactNode }) {
  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div><h1 className="text-xl font-semibold">{title}</h1>{sub && <p className="mt-0.5 text-sm text-muted">{sub}</p>}</div>
        {actions}
      </header>
      {children}
    </div>
  )
}

export function Card({ title, sub, children, className = '' }: { title?: string; sub?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`card min-w-0 ${className}`}>
      {title && <h2 className="title">{title}</h2>}
      {sub && <p className="sub mt-0.5">{sub}</p>}
      <div className={title ? 'mt-3' : ''}>{children}</div>
    </section>
  )
}

/** Shows loading and error states, then the data. */
export function Loaded<T>({ query, children }: { query: UseQueryResult<T>; children: (data: T) => ReactNode }) {
  if (query.data !== undefined) return <div className={query.isPlaceholderData ? 'opacity-60' : undefined}>{children(query.data)}</div>
  if (query.isError) return (
    <div className="card flex flex-wrap items-center gap-3 text-sm" role="alert">
      <Icon name="alert" className="size-4 text-bad" /><span>Could not load the data: {query.error.message}</span>
      <button className="btn-light" onClick={() => void query.refetch()}>Try again</button>
    </div>)
  return <div className="card h-40 animate-pulse" aria-label="Loading" />
}

export const Empty = ({ children }: { children: ReactNode }) => <p className="py-6 text-center text-sm text-muted">{children}</p>

export const ErrorText = ({ error }: { error: Error | null }) => error && <p role="alert" className="text-sm text-bad">{error.message}</p>

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return <div className="card"><div className="sub">{label}</div><div className="mt-1 text-2xl font-semibold">{value}</div>{hint && <div className="sub mt-1">{hint}</div>}</div>
}

export function QualificationBadge({ value }: { value: Qualification | null }) {
  const q = QUALIFICATION[value ?? 'unclear']
  return <span className={`badge ${q.className}`} title={q.hint}>{value === 'qualified' && <Icon name="check" className="size-3" />}{q.label}</span>
}

export function LanguageList({ languages }: { languages: Language[] | null }) {
  if (!languages?.length) return <span className="text-faint">No language named</span>
  const label = (l: Language) => `${LANGUAGES[l.language] ?? l.language}${l.level ? ` ${l.level}` : ''}`
  const groups = [
    languages.filter(l => l.importance === 'required').map(label).join(', '),
    languages.filter(l => l.importance === 'alternative').map(label).join(' or '),
    languages.filter(l => l.importance === 'preferred').map(label).join(', '),
  ]
  return <span>{[groups[0], groups[1], groups[2] && `optional: ${groups[2]}`].filter(Boolean).join(' · ')}</span>
}

export function Select({ label, value, onChange, options, all = 'All' }: {
  label: string; value: string | number | undefined; onChange: (v: string | undefined) => void; options: [string | number, string][]; all?: string | null
}) {
  return (
    <label className="label">{label}
      <select className="input" value={value ?? ''} onChange={e => onChange(e.target.value || undefined)}>
        {all !== null && <option value="">{all}</option>}
        {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
      </select>
    </label>
  )
}
