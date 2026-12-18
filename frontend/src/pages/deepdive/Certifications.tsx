import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type JobQuery, type SelectionQuery } from '../../api'
import { Icon } from '../../components/Icon'
import { Loaded, QualificationBadge } from '../../components/ui'
import { day, percent, plural } from '../../format'
import { t } from '../../i18n'
import { useChange } from '../../navigation'

const FIRST = 10

/** Certifications the jobs name, most named first. A row opens its jobs, a job opens its panel. */
export function Certifications({ filter }: { filter: JobQuery & SelectionQuery }) {
  const query = useQuery({ queryKey: ['certifications', filter], queryFn: () => api.certifications(filter), placeholderData: keepPreviousData })
  const [open, setOpen] = useState<number | null>(null)
  const [all, setAll] = useState(false)
  const change = useChange()
  return (
    <Loaded query={query}>{d => {
      const most = Math.max(1, ...d.certifications.map(c => c.jobs))
      return !d.certifications.length ? <p className="py-6 text-sm text-muted">{t('No certification named in these jobs.')}</p> : (
        <>
          <p className="mb-3 text-sm">{t('{n} of {total} jobs name a certification', { n: d.naming, total: d.jobs })}</p>
          <ul className="divide-y divide-line">{(all ? d.certifications : d.certifications.slice(0, FIRST)).map(c => (
            <li key={c.id}>
              <button className="grid w-full gap-x-6 gap-y-1 px-2 py-2.5 text-left hover:bg-surface-2 sm:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1.4fr)]" aria-expanded={open === c.id} onClick={() => setOpen(open === c.id ? null : c.id)}>
                <span className="flex min-w-0 items-center gap-2"><Icon name="down" className={`size-3.5 shrink-0 text-muted transition-transform ${open === c.id ? '' : '-rotate-90'}`} />
                  <span className="min-w-0"><b className="block truncate text-sm font-medium">{c.name}</b>{c.vendor && <span className="sub block truncate">{c.vendor}</span>}</span></span>
                <span className="flex items-center gap-2"><i className="h-2 bg-market" style={{ width: `${Math.max(3, 70 * c.jobs / most)}%` }} />
                  <span className="num shrink-0 text-xs">{plural(c.jobs, 'job')} · {percent(c.jobs, d.jobs)}</span></span>
                <span className="sub self-center truncate">{c.companies.join(', ')}</span>
              </button>
              {open === c.id && <ul className="mb-3 ml-8 space-y-1">{c.postings.map(j => (
                <li key={j.id}><button className="flex w-full flex-wrap items-baseline gap-x-3 gap-y-1 px-2 py-1 text-left text-sm hover:bg-surface-2" onClick={() => change({ job: j.id })}>
                  <span className="font-medium hover:underline">{j.title}</span><span className="text-muted">{j.company ?? t('Company not named')} · {day(j.posted_on)}</span>
                  <QualificationBadge value={j.qualification} /></button></li>))}
                {c.jobs > c.postings.length && <li className="sub px-2">{t('The {n} newest are shown.', { n: c.postings.length })}</li>}
              </ul>}
            </li>))}</ul>
          {!all && d.certifications.length > FIRST && <button className="btn-light mt-3" onClick={() => setAll(true)}>{t('Show all {n}', { n: d.certifications.length })}</button>}
        </>)
    }}</Loaded>
  )
}
