import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type CertificationList, type JobQuery, type SelectionQuery } from '../../api'
import { Icon } from '../../components/Icon'
import { Loaded, QualificationBadge } from '../../components/ui'
import { day, percent, plural } from '../../format'
import { t } from '../../i18n'
import { useChange } from '../../navigation'

const FIRST = 10
type Certification = CertificationList['certifications'][number]

const Chevron = ({ open }: { open: boolean }) => <Icon name="down" className={`size-3.5 shrink-0 text-muted transition-transform ${open ? '' : '-rotate-90'}`} />

/** The most named certifications; one opens the companies that name it, a company opens its jobs. */
export function Certifications({ filter }: { filter: JobQuery & SelectionQuery }) {
  const query = useQuery({ queryKey: ['certifications', filter], queryFn: () => api.certifications(filter), placeholderData: keepPreviousData })
  const [open, setOpen] = useState<number | null>(null)
  const [all, setAll] = useState(false)
  return (
    <Loaded query={query}>{d => {
      const most = Math.max(1, ...d.certifications.map(c => c.jobs))
      if (!d.certifications.length) return <p className="py-6 text-sm text-muted">{t('No certification named in these jobs.')}</p>
      return (
        <>
          <p className="mb-3 text-sm">{t('{n} of {total} jobs name a certification', { n: d.naming, total: d.jobs })}</p>
          <ol>{(all ? d.certifications : d.certifications.slice(0, FIRST)).map((c, rank) => (
            <li key={c.id}>
              <button className={`grid w-full grid-cols-[1.5rem_minmax(0,1fr)] items-center gap-x-2 px-2 py-2 text-left hover:bg-surface-2 sm:grid-cols-[1.5rem_minmax(0,22rem)_minmax(0,1fr)] ${open === c.id ? 'bg-surface-2' : ''}`}
                      aria-expanded={open === c.id} onClick={() => setOpen(open === c.id ? null : c.id)}>
                <span className="num text-xs text-faint">{rank + 1}</span>
                <span className="flex min-w-0 items-center gap-1.5"><Chevron open={open === c.id} /><span className="truncate text-sm font-medium">{c.name}</span>
                  {c.vendor && <span className="sub shrink-0 truncate">{c.vendor}</span>}</span>
                <span className="col-start-2 flex items-center gap-2 sm:col-start-3">
                  <i className="h-2.5 bg-market" style={{ width: `${Math.max(2, 75 * c.jobs / most)}%` }} />
                  <span className="num shrink-0 text-xs">{plural(c.jobs, 'job')} · {percent(c.jobs, d.jobs)}</span></span>
              </button>
              {open === c.id && <Companies certification={c} />}
            </li>))}</ol>
          {!all && d.certifications.length > FIRST && <button className="btn-light mt-3" onClick={() => setAll(true)}>{t('Show all {n}', { n: d.certifications.length })}</button>}
        </>)
    }}</Loaded>
  )
}

function Companies({ certification }: { certification: Certification }) {
  const [open, setOpen] = useState<number | null | undefined>(undefined)
  const change = useChange()
  return (
    <ul className="mb-3 ml-8 border-l border-line pl-3">{certification.companies.map(company => {
      const isOpen = open === company.id
      return (
        <li key={company.id ?? 'none'}>
          <button className="grid w-full grid-cols-[minmax(0,1fr)] items-center gap-x-3 gap-y-1 px-2 py-1.5 text-left hover:bg-surface-2 sm:grid-cols-[minmax(0,14rem)_minmax(0,1fr)]"
                  aria-expanded={isOpen} onClick={() => setOpen(isOpen ? undefined : company.id)}>
            <span className="flex min-w-0 items-center gap-1.5"><Chevron open={isOpen} /><span className="truncate text-sm">{company.name ?? t('Company not named')}</span></span>
            <span className="flex items-center gap-2"><i className="h-1.5 bg-market/70" style={{ width: `${Math.max(2, 60 * company.jobs / certification.jobs)}%` }} />
              <span className="num shrink-0 text-xs text-muted">{plural(company.jobs, 'job')}</span></span>
          </button>
          {isOpen && <ul className="mb-2 ml-6 space-y-0.5">{company.postings.map(j => (
            <li key={j.id}><button className="flex w-full flex-wrap items-baseline gap-x-3 gap-y-1 px-2 py-1 text-left text-sm hover:bg-surface-2" onClick={() => change({ job: j.id })}>
              <span className="font-medium hover:underline">{j.title}</span><span className="text-muted">{day(j.posted_on)}</span>
              <QualificationBadge value={j.qualification} /></button></li>))}
            {company.jobs > company.postings.length && <li className="sub px-2">{t('The {n} newest are shown.', { n: company.postings.length })}</li>}
          </ul>}
        </li>)
    })}</ul>
  )
}
