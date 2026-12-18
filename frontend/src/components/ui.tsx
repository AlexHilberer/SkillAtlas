import type { UseQueryResult } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import type { Language, Qualification } from '../api'
import { LANGUAGES, QUALIFICATION } from '../format'
import { t } from '../i18n'
import { Icon } from './Icon'

/** `onBlank` runs on a click beside everything that can be clicked. */
export function Card({ title, sub, children, className = '', actions, open = false, onBlank }: { title?: string; sub?: ReactNode; children: ReactNode; className?: string; actions?: ReactNode; open?: boolean; onBlank?: () => void }) {
  return (
    <section className={`${open ? 'open' : 'card'} ${className}`} onClick={onBlank && (e => { if (!(e.target as Element).closest('button, a, input, canvas, [role=button], [data-pick], g.cursor-pointer')) onBlank() })}>
      {title && <div className="flex flex-wrap items-start justify-between gap-2"><div><h2 className="title">{title}</h2>{sub && <p className="sub mt-1">{sub}</p>}</div>{actions}</div>}
      <div className={title ? 'mt-4' : ''}>{children}</div>
    </section>
  )
}

/** Shows loading and error states, then the data. */
export function Loaded<T>({ query, children }: { query: UseQueryResult<T>; children: (data: T) => ReactNode }) {
  if (query.data !== undefined) return <div className={`transition-opacity ${query.isPlaceholderData ? 'opacity-60 delay-300' : ''}`}>{children(query.data)}</div>
  if (query.isError) return (
    <div className="card flex flex-wrap items-center gap-3 text-sm" role="alert">
      <Icon name="alert" className="size-4 text-bad" /><span>{t('Could not load the data: {message}', { message: query.error.message })}</span>
      <button className="btn-light" onClick={() => void query.refetch()}>{t('Try again')}</button>
    </div>)
  return <div className="card h-40 animate-pulse" aria-label={t('Loading')} />
}

export const Empty = ({ children }: { children: ReactNode }) => <p className="py-6 text-center text-sm text-muted">{children}</p>

export const ErrorText = ({ error }: { error: Error | null }) => error && <p role="alert" className="text-sm text-bad">{error.message}</p>

export function QualificationBadge({ value }: { value: Qualification | null }) {
  const q = QUALIFICATION[value ?? 'unclear']
  return <span className={`badge ${q.className}`} title={q.hint}>{value === 'qualified' && <Icon name="check" className="size-3" />}{q.label}</span>
}

export function LanguageList({ languages }: { languages: Language[] | null }) {
  if (!languages?.some(l => l.importance === 'required' || l.importance === 'alternative')) return <span className="text-faint">{t('None required')}</span>
  const label = (l: Language) => `${LANGUAGES[l.language] ?? l.language}${l.level ? ` ${l.level}` : ''}`
  const groups = [
    languages.filter(l => l.importance === 'required').map(label).join(', '),
    languages.filter(l => l.importance === 'alternative').map(label).join(t(' or ')),
  ]
  return <span>{groups.filter(Boolean).join(' · ')}</span>
}

export function Select({ label, value, onChange, options, all = t('All') }: {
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
