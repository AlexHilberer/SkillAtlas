import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type CompanyOverview, type JobQuery, type SelectionQuery } from '../../api'
import { Icon } from '../../components/Icon'
import { JobTable } from '../../components/JobTable'
import { Card, Loaded } from '../../components/ui'
import { cssShare, day, industryName, percent, plural } from '../../format'
import { locale, t } from '../../i18n'
import { Certifications } from './Certifications'
import { useSelection } from './selection'

const FIRST = 8, FITTING = 10
const euro = new Intl.NumberFormat(locale, { style: 'currency', currency: 'EUR', maximumFractionDigits: 0, notation: 'compact' })
type Company = CompanyOverview['companies'][number]

/** Where I fit, what each industry asks for, and what each company uses. Selecting a company narrows its jobs and every other tab. */
export function CompaniesTab({ filter }: { filter: JobQuery & SelectionQuery }) {
  const s = useSelection()
  const query = useQuery({ queryKey: ['companies-overview', filter], queryFn: () => api.companyOverview(filter), placeholderData: keepPreviousData })
  const pick = (c: { id: number; name: string }) => s.toggle({ dim: 'companies', value: c.id, label: c.name })
  return (
    <Loaded query={query}>{d => (
      <div className="grid gap-6 lg:grid-cols-6">
        <Card title={t('Where you fit')} sub={t('Companies with the most jobs you qualify or nearly qualify for, and their average score')} className="lg:col-span-6" onBlank={() => s.clear('companies')}>
          <Fitting companies={d.companies} onPick={pick} isSelected={id => s.has('companies', id)} />
        </Card>
        <Card title={t('What industries ask for more than others')} sub={t('Skills an industry names clearly more often than all other jobs. Select an industry to compare it.')} className="lg:col-span-6" onBlank={() => s.clear('industries')}>
          <IndustrySkills industries={d.industry_skills} />
        </Card>
        <Card title={t('Certifications named')} sub={t('Named as a requirement or an advantage, by provider. Open a provider for its certificates, a certificate for its jobs. The pencil corrects them.')} className="lg:col-span-6">
          <Certifications filter={filter} />
        </Card>
        <Card title={t('Companies')} sub={t('The skills each company names most, how often it posts and the salaries stated in its ads')} className="lg:col-span-6" onBlank={() => s.clear('companies')}>
          <CompanyCards companies={d.companies} onPick={pick} isSelected={id => s.has('companies', id)} />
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
    <>
      <ul className="grid gap-x-8 md:grid-cols-2">{ranked.map(c => (
        <li key={c.id}><button className={row(isSelected(c.id))} aria-pressed={isSelected(c.id)} onClick={() => onPick(c)}>
          <span className="flex items-baseline gap-3 text-sm"><span className="truncate">{c.name}</span>
            <span className="ml-auto shrink-0 text-xs text-muted">{t('{n} of {jobs} within reach', { n: c.qualified + c.stretch, jobs: c.jobs })} · <span className="num text-ink">Ø {c.score_avg}</span></span></span>
          <span className="mt-1.5 flex h-2 gap-px" style={{ width: cssShare(c.jobs, most) }} aria-hidden>
            <i className="bg-you" style={{ flexGrow: c.qualified }} /><i className="bg-market" style={{ flexGrow: c.stretch }} /><i className="bg-unfit/70" style={{ flexGrow: c.not_yet }} />
          </span>
        </button></li>))}
      </ul>
      <p className="sub mt-3 flex flex-wrap gap-x-4 gap-y-1 px-2"><Key className="bg-you" text={t('Qualified')} /><Key className="bg-market" text={t('Stretch')} /><Key className="bg-unfit/70" text={t('Not yet')} /></p>
    </>
  )
}

const Key = ({ className, text }: { className: string; text: string }) => <span className="flex items-center gap-1.5"><i className={`size-2.5 ${className}`} />{text}</span>

/** One skill as a bar of its share; a white mark shows the share elsewhere, when there is one. */
function SkillRow({ k, others }: { k: CompanyOverview['companies'][number]['skills'][number]; others?: number }) {
  const s = useSelection()
  const shares = others === undefined ? percent(k.jobs, k.jobs / k.share) : t('{share} of their jobs, {others} of the others', { share: percent(k.share * 1000, 1000), others: percent(others * 1000, 1000) })
  return (
    <li><button className={row(s.has('skills', k.id))} aria-pressed={s.has('skills', k.id)} onClick={() => s.toggle({ dim: 'skills', value: k.id, label: k.name })} title={shares}>
      <span className="flex items-baseline gap-2 text-sm"><span className="truncate">{k.name}</span>{k.known && <Icon name="check" className="size-3.5 shrink-0 self-center text-you-text" />}
        {others === undefined && <span className="num ml-auto shrink-0 text-xs text-muted">{shares}</span>}</span>
      <span className="relative mt-1.5 block h-1.5 bg-line" aria-hidden><span className="absolute inset-y-0 left-0 bg-market" style={{ width: `${100 * k.share}%` }} />
        {others !== undefined && <span className="absolute -inset-y-0.5 w-0.5 bg-ink" style={{ left: `${100 * others}%` }} />}</span>
      {others !== undefined && <span className="sub mt-1 block">{shares}</span>}
    </button></li>
  )
}

function IndustrySkills({ industries }: { industries: CompanyOverview['industry_skills'] }) {
  const s = useSelection()
  return (
    <div className="grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-3">{Object.entries(industries).map(([industry, d]) => (
      <section key={industry} className="min-w-0">
        <button className={`${row(s.has('industries', industry))} !py-1`} aria-pressed={s.has('industries', industry)} onClick={() => s.toggle({ dim: 'industries', value: industry, label: industryName(industry) })}>
          <h3 className="truncate text-sm font-medium">{industryName(industry)}</h3><span className="sub">{plural(d.jobs, 'job')}</span>
        </button>
        {d.skills.length ? <ul className="mt-2">{d.skills.map(k => <SkillRow key={k.id} k={k} others={k.others} />)}</ul>
          : <p className="mt-2 px-2 text-sm text-muted">{t('Asks for about what everyone asks for.')}</p>}
      </section>))}</div>
  )
}

function CompanyCards({ companies, onPick, isSelected }: { companies: Company[] } & Pickable) {
  const [text, setText] = useState('')
  const [all, setAll] = useState(false)
  const shown = companies.filter(c => c.name.toLowerCase().includes(text.trim().toLowerCase()))
    .toSorted((a, b) => Number(isSelected(b.id)) - Number(isSelected(a.id)))
  const most = Math.max(1, ...companies.flatMap(c => c.weeks))
  return (
    <>
      <input className="input mb-4 max-w-sm" value={text} onChange={e => setText(e.target.value)} placeholder={t('Search a company')} aria-label={t('Search a company')} />
      {shown.length ? <div className="grid gap-x-8 gap-y-7 sm:grid-cols-2 xl:grid-cols-4">{(all ? shown : shown.slice(0, FIRST)).map(c => (
        <section key={c.id} className="min-w-0">
          <button className={`${row(isSelected(c.id))} !py-1`} aria-pressed={isSelected(c.id)} onClick={() => onPick(c)}>
            <h3 className="truncate text-sm font-medium">{c.name}</h3>
            <span className="sub block truncate">{industryName(c.industry)}</span>
            <span className="mt-1.5 flex items-end gap-px" aria-hidden title={t('Jobs per week, oldest left')}>{c.weeks.map((n, i) => <i key={i} className="w-1.5 bg-market" style={{ height: `${3 + 13 * n / most}px`, opacity: n ? 1 : .25 }} />)}</span>
            <span className="sub mt-1 block">{plural(c.jobs, 'job')} · {t('{n} a week', { n: c.per_week.toLocaleString(locale) })} · {t('last {date}', { date: day(c.last_posted) })}</span>
            <span className="sub block">{c.salary_min ? t('{from} to {to} a year, from {ads}', { from: euro.format(c.salary_min), to: euro.format(c.salary_max!), ads: plural(c.salary_jobs, 'ad') }) : t('No salary stated')}</span>
          </button>
          {c.skills.length ? <ul className="mt-2">{c.skills.map(k => <SkillRow key={k.id} k={k} />)}</ul> : <p className="mt-2 px-2 text-sm text-muted">{t('No skills named')}</p>}
        </section>))}</div> : <p className="py-6 text-sm text-muted">{t('No company matches.')}</p>}
      {!all && shown.length > FIRST && <button className="btn-light mt-5" onClick={() => setAll(true)}>{t('Show all {n}', { n: shown.length })}</button>}
    </>
  )
}
