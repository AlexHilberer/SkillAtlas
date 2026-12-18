import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type JobQuery, type SelectionQuery } from '../../api'
import { JobTable } from '../../components/JobTable'
import { Card, Loaded } from '../../components/ui'
import { day, industryName, plural } from '../../format'
import { locale, t } from '../../i18n'
import { useSelection } from './selection'

const FIRST = 20
const euro = new Intl.NumberFormat(locale, { style: 'currency', currency: 'EUR', maximumFractionDigits: 0, notation: 'compact' })

/** Who posts the filtered jobs. Selecting a company narrows its jobs below and every other tab. */
export function CompaniesTab({ filter }: { filter: JobQuery & SelectionQuery }) {
  const s = useSelection()
  const query = useQuery({ queryKey: ['companies-overview', filter], queryFn: () => api.companyOverview(filter), placeholderData: keepPreviousData })
  const [text, setText] = useState('')
  const [all, setAll] = useState(false)
  return (
    <div className="grid gap-6">
      <Card title={t('Companies')} sub={t('Jobs in the period, how often they post, salaries stated in the ads and the skills they ask for most. Select companies to see their jobs.')} onBlank={() => s.clear('companies')}>
        <input className="input mb-3 max-w-sm" value={text} onChange={e => setText(e.target.value)} placeholder={t('Search a company')} aria-label={t('Search a company')} />
        <Loaded query={query}>{d => {
          const shown = d.companies.filter(c => c.name.toLowerCase().includes(text.trim().toLowerCase()))
          const most = Math.max(1, ...d.companies.flatMap(c => c.weeks))
          return shown.length ? (<>
            <ul className="divide-y divide-line">{(all ? shown : shown.slice(0, FIRST)).map(c => {
              const selected = s.has('companies', c.id)
              return (
                <li key={c.id}>
                  <button className={`grid w-full gap-x-6 gap-y-1.5 px-2 py-3 text-left sm:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_minmax(0,1.6fr)] ${selected ? 'bg-surface-2 outline outline-1 outline-ink' : 'hover:bg-surface-2'}`}
                          aria-pressed={selected} onClick={() => s.toggle({ dim: 'companies', value: c.id, label: c.name })}>
                    <span className="min-w-0"><b className="block truncate font-medium">{c.name}</b><span className="sub block truncate">{industryName(c.industry)}</span></span>
                    <span className="min-w-0 text-sm">
                      <span className="flex items-end gap-px" aria-hidden title={t('Jobs per week, oldest left')}>{c.weeks.map((n, i) => <i key={i} className="w-1.5 bg-market" style={{ height: `${3 + 17 * n / most}px`, opacity: n ? 1 : .25 }} />)}</span>
                      <span className="sub mt-1 block">{plural(c.jobs, 'job')} · {t('{n} a week', { n: c.per_week.toLocaleString(locale) })} · {t('last {date}', { date: day(c.last_posted) })}</span>
                    </span>
                    <span className="min-w-0 text-sm">
                      <span className="block">{c.salary_min ? t('{from} to {to} a year, from {ads}', { from: euro.format(c.salary_min), to: euro.format(c.salary_max!), ads: plural(c.salary_jobs, 'ad') }) : <span className="text-muted">{t('No salary stated')}</span>}</span>
                      <span className="sub mt-1 block truncate">{c.skills.join(', ') || t('No skills named')}</span>
                    </span>
                  </button>
                </li>)
            })}</ul>
            {!all && shown.length > FIRST && <button className="btn-light mt-3" onClick={() => setAll(true)}>{t('Show all {n}', { n: shown.length })}</button>}
          </>) : <p className="py-6 text-sm text-muted">{t('No company matches.')}</p>
        }}</Loaded>
      </Card>
      {s.uses('companies') && <Card title={t('Their jobs')}><JobTable key={JSON.stringify(filter)} filter={filter} /></Card>}
    </div>
  )
}
