import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type CompanyOverview, type JobQuery, type SelectionQuery } from '../../api'
import { Icon } from '../../components/Icon'
import { JobTable } from '../../components/JobTable'
import { Card, Loaded } from '../../components/ui'
import { cssShare, day, industryName, percent, plural } from '../../format'
import { locale, t } from '../../i18n'
import { useSelection } from './selection'

const FIRST = 20, FITTING = 10
const euro = new Intl.NumberFormat(locale, { style: 'currency', currency: 'EUR', maximumFractionDigits: 0, notation: 'compact' })
const times = new Intl.NumberFormat(locale, { maximumFractionDigits: 1 })
type Company = CompanyOverview['companies'][number]

/** Where I fit, who posts more, and what sets each company apart. Selecting a company narrows its jobs and every other tab. */
export function CompaniesTab({ filter }: { filter: JobQuery & SelectionQuery }) {
  const s = useSelection()
  const query = useQuery({ queryKey: ['companies-overview', filter], queryFn: () => api.companyOverview(filter), placeholderData: keepPreviousData })
  const pick = (c: { id: number; name: string }) => s.toggle({ dim: 'companies', value: c.id, label: c.name })
  return (
    <Loaded query={query}>{d => (
      <div className="grid gap-6 lg:grid-cols-6">
        <Card title={t('Where you fit')} sub={t('Companies with the most jobs you qualify or nearly qualify for, and their average score')} className="lg:col-span-3" onBlank={() => s.clear('companies')}>
          <Fitting companies={d.companies} onPick={pick} isSelected={id => s.has('companies', id)} />
        </Card>
        <Card title={t('Who is posting more')} sub={t('Share of all jobs: the last 4 weeks against the 8 before. Ignores the period.')} className="lg:col-span-3" onBlank={() => s.clear('companies')}>
          <Growth growth={d.growth} onPick={pick} isSelected={id => s.has('companies', id)} />
        </Card>
        <Card title={t('What they ask for more than others')} sub={s.uses('companies') ? t('Skills named clearly more often in the selected companies than in all other jobs')
          : t('The companies with the most jobs and the skills they name clearly more often than all other jobs. Select a company for more.')} className="lg:col-span-6">
          <Distinct companies={d.companies} distinct={d.distinct} />
        </Card>
        <Card title={t('All companies')} sub={t('Jobs in the period, how often they post, salaries stated in the ads and the skills they ask for most')} className="lg:col-span-6" onBlank={() => s.clear('companies')}>
          <AllCompanies companies={d.companies} onPick={pick} isSelected={id => s.has('companies', id)} />
        </Card>
        {s.uses('companies') && <Card title={t('Their jobs')} className="lg:col-span-6"><JobTable key={JSON.stringify(filter)} filter={filter} /></Card>}
      </div>)}
    </Loaded>
  )
}

type Pickable = { onPick: (c: { id: number; name: string }) => void; isSelected: (id: number) => boolean }
const row = (selected: boolean) => `block w-full border-l-2 px-2 py-2 text-left hover:bg-surface-2 ${selected ? 'border-ink bg-surface-2' : 'border-transparent'}`

function Fitting({ companies, onPick, isSelected }: { companies: Company[] } & Pickable) {
  const ranked = companies.filter(c => c.qualified + c.stretch).toSorted((a, b) => b.qualified + b.stretch - (a.qualified + a.stretch) || b.score_avg - a.score_avg).slice(0, FITTING)
  if (!ranked.length) return <p className="py-6 text-sm text-muted">{t('No job within reach yet. Add skills to your profile.')}</p>
  const most = Math.max(...ranked.map(c => c.jobs))
  return (
    <ul>{ranked.map(c => (
      <li key={c.id}><button className={row(isSelected(c.id))} aria-pressed={isSelected(c.id)} onClick={() => onPick(c)}>
        <span className="flex items-baseline gap-3 text-sm"><span className="truncate">{c.name}</span>
          <span className="ml-auto shrink-0 text-xs text-muted">{t('{n} of {jobs} within reach', { n: c.qualified + c.stretch, jobs: c.jobs })} · <span className="num text-ink">Ø {c.score_avg}</span></span></span>
        <span className="mt-1.5 flex h-2 gap-px" style={{ width: cssShare(c.jobs, most) }} aria-hidden>
          <i className="bg-you" style={{ flexGrow: c.qualified }} /><i className="bg-market" style={{ flexGrow: c.stretch }} /><i className="bg-unfit/70" style={{ flexGrow: c.not_yet }} />
        </span>
      </button></li>))}
      <li className="sub mt-3 flex flex-wrap gap-x-4 gap-y-1 px-2"><Key className="bg-you" text={t('Qualified')} /><Key className="bg-market" text={t('Stretch')} /><Key className="bg-unfit/70" text={t('Not yet')} /></li>
    </ul>
  )
}

const Key = ({ className, text }: { className: string; text: string }) => <span className="flex items-center gap-1.5"><i className={`size-2.5 ${className}`} />{text}</span>

function Growth({ growth, onPick, isSelected }: { growth: CompanyOverview['growth'] } & Pickable) {
  const most = Math.max(.01, ...[...growth.more, ...growth.less].flatMap(k => [k.before, k.now]))
  const list = (title: string, items: CompanyOverview['growth']['more']) => (
    <section><h3 className="text-sm font-medium">{title}</h3>
      {items.length ? <ul className="mt-1">{items.map(k => (
        <li key={k.id}><button className={row(isSelected(k.id))} aria-pressed={isSelected(k.id)} onClick={() => onPick(k)}
                               title={t('{before} of the jobs before, {now} in the last 4 weeks', { before: percent(k.before * 1000, 1000), now: percent(k.now * 1000, 1000) })}>
          <span className="flex items-baseline gap-2 text-sm"><span className="truncate">{k.name}</span>{!k.clear && <span className="shrink-0 text-xs text-faint">{t('may be chance')}</span>}
            <span className="num ml-auto shrink-0 text-xs text-muted">{percent(k.before * 1000, 1000)} → <span className="text-ink">{percent(k.now * 1000, 1000)}</span></span></span>
          <span className="relative mx-1.5 mt-1.5 block h-3" aria-hidden>
            <span className="absolute inset-x-0 top-1/2 h-px bg-line" />
            <span className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-market" style={{ left: `${100 * Math.min(k.before, k.now) / most}%`, width: `${100 * Math.abs(k.now - k.before) / most}%` }} />
            <span className="absolute top-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-market-text bg-surface" style={{ left: `${100 * k.before / most}%` }} />
            <span className="absolute top-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-market-text" style={{ left: `${100 * k.now / most}%` }} />
          </span>
        </button></li>))}</ul> : <p className="mt-2 text-sm text-muted">{t('No company stands out.')}</p>}
    </section>)
  return (
    <div className="grid gap-6">
      {list(t('More than before'), growth.more)}
      {list(t('Less than before'), growth.less)}
      <p className="sub">{t('Daily collection started in mid December, so earlier weeks miss ads that had already closed. Read this as a hint until about March 2027.')}</p>
    </div>
  )
}

function Distinct({ companies, distinct }: { companies: Company[]; distinct: CompanyOverview['distinct'] }) {
  const s = useSelection()
  const names = new Map(companies.map(c => [String(c.id), c]))
  const shown = Object.entries(distinct)
  return (
    <div className="grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-3">{shown.map(([id, skills]) => (
      <section key={id} className="min-w-0">
        <h3 className="truncate text-sm font-medium">{names.get(id)?.name ?? '–'}</h3>
        <p className="sub">{names.get(id) ? `${plural(names.get(id)!.jobs, 'job')} · ${industryName(names.get(id)!.industry)}` : ''}</p>
        {skills.length ? <ul className="mt-2">{skills.map(k => (
          <li key={k.id}><button className={row(s.has('skills', k.id))} aria-pressed={s.has('skills', k.id)} onClick={() => s.toggle({ dim: 'skills', value: k.id, label: k.name })}
                                 title={t('{share} of their jobs, {others} of the others', { share: percent(k.share * 1000, 1000), others: percent(k.others * 1000, 1000) })}>
            <span className="flex items-baseline gap-2 text-sm"><span className="truncate">{k.name}</span>{k.known && <Icon name="check" className="size-3.5 shrink-0 self-center text-you-text" />}
              <span className="num ml-auto shrink-0 text-xs text-ink">{k.lift ? t('{n}×', { n: times.format(k.lift) }) : t('only here')}</span></span>
            <span className="relative mt-1.5 block h-1.5 bg-line" aria-hidden><span className="absolute inset-y-0 left-0 bg-market" style={{ width: `${100 * k.share}%` }} />
              <span className="absolute -inset-y-0.5 w-0.5 bg-ink" style={{ left: `${100 * k.others}%` }} /></span>
            <span className="sub mt-1 block">{t('{share} of their jobs, {others} of the others', { share: percent(k.share * 1000, 1000), others: percent(k.others * 1000, 1000) })}</span>
          </button></li>))}</ul> : <p className="mt-2 text-sm text-muted">{t('Asks for about what everyone asks for.')}</p>}
      </section>))}</div>
  )
}

function AllCompanies({ companies, onPick, isSelected }: { companies: Company[] } & Pickable) {
  const [text, setText] = useState('')
  const [all, setAll] = useState(false)
  const shown = companies.filter(c => c.name.toLowerCase().includes(text.trim().toLowerCase()))
  const most = Math.max(1, ...companies.flatMap(c => c.weeks))
  return (
    <>
      <input className="input mb-3 max-w-sm" value={text} onChange={e => setText(e.target.value)} placeholder={t('Search a company')} aria-label={t('Search a company')} />
      {shown.length ? <ul className="divide-y divide-line">{(all ? shown : shown.slice(0, FIRST)).map(c => (
        <li key={c.id}><button className={`grid w-full gap-x-6 gap-y-1.5 px-2 py-3 text-left sm:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_minmax(0,1.6fr)] ${isSelected(c.id) ? 'bg-surface-2 outline outline-1 outline-ink' : 'hover:bg-surface-2'}`}
                               aria-pressed={isSelected(c.id)} onClick={() => onPick(c)}>
          <span className="min-w-0"><b className="block truncate font-medium">{c.name}</b><span className="sub block truncate">{industryName(c.industry)}</span></span>
          <span className="min-w-0 text-sm">
            <span className="flex items-end gap-px" aria-hidden title={t('Jobs per week, oldest left')}>{c.weeks.map((n, i) => <i key={i} className="w-1.5 bg-market" style={{ height: `${3 + 17 * n / most}px`, opacity: n ? 1 : .25 }} />)}</span>
            <span className="sub mt-1 block">{plural(c.jobs, 'job')} · {t('{n} a week', { n: c.per_week.toLocaleString(locale) })} · {t('last {date}', { date: day(c.last_posted) })}</span>
          </span>
          <span className="min-w-0 text-sm">
            <span className="block">{c.salary_min ? t('{from} to {to} a year, from {ads}', { from: euro.format(c.salary_min), to: euro.format(c.salary_max!), ads: plural(c.salary_jobs, 'ad') }) : <span className="text-muted">{t('No salary stated')}</span>}</span>
            <span className="sub mt-1 block truncate">{c.skills.join(', ') || t('No skills named')}</span>
          </span>
        </button></li>))}</ul> : <p className="py-6 text-sm text-muted">{t('No company matches.')}</p>}
      {!all && shown.length > FIRST && <button className="btn-light mt-3" onClick={() => setAll(true)}>{t('Show all {n}', { n: shown.length })}</button>}
    </>
  )
}
