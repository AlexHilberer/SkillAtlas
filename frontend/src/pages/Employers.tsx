import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useSearch } from '@tanstack/react-router'
import { useState } from 'react'
import { api, type Country, type Employers, type Field } from '../api'
import { Bars } from '../components/Bars'
import { Icon } from '../components/Icon'
import { JobCard } from '../components/JobCard'
import { Card, Loaded } from '../components/ui'
import { industryName, percent, plural } from '../format'
import { t } from '../i18n'
import { onlyFilters } from '../navigation'

const COUNTRIES: [Country, string][] = [['lu', t('Luxembourg')], ['de', t('Germany')], ['all', t('Both')]]
const FIELDS: [Field, string][] = [['all', t('All fields')], ['data', t('Data and AI')], ['platform', t('Cloud and platform')], ['software', t('Software')]]
type Employer = Employers['employers'][number]

/** Employers ranked by their jobs in a field, with what they ask for. Consultancies, staffing agencies and research can be left out. */
export function EmployersPage() {
  const filter = onlyFilters(useSearch({ from: '__root__' }))
  const [field, setField] = useState<Field>('data')
  const [country, setCountry] = useState<Country>('lu')
  const [inHouse, setInHouse] = useState(true)
  const query = useQuery({ queryKey: ['employers', filter, field, country, inHouse], queryFn: () => api.employers({ ...filter, field, country, in_house: inHouse }), placeholderData: keepPreviousData })
  return (
    <div className="mx-auto max-w-[92rem] px-4 pt-6 md:px-8">
      <h1 className="sr-only">{t('Employers')}</h1>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3 border-b border-line pb-4">
        <div role="group" aria-label={t('Country')} className="flex flex-wrap gap-1">{COUNTRIES.map(([id, label]) => (
          <button key={id} aria-pressed={country === id} onClick={() => setCountry(id)} className={`border px-3 py-1.5 font-mono text-xs ${country === id ? 'border-market-text bg-surface text-ink' : 'border-line text-muted hover:text-ink'}`}>{label}</button>))}</div>
        <div role="group" aria-label={t('Field')} className="flex flex-wrap gap-1">{FIELDS.map(([id, label]) => (
          <button key={id} aria-pressed={field === id} onClick={() => setField(id)} className={`border px-3 py-1.5 font-mono text-xs ${field === id ? 'border-market-text bg-surface text-ink' : 'border-line text-muted hover:text-ink'}`}>{label}</button>))}</div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={inHouse} onChange={e => setInHouse(e.target.checked)} />{t('Leave out consultancies, staffing and research')}</label>
      </div>
      <div className="pt-6">
        <Loaded query={query}>{d => d.jobs ? (
          <div className="grid gap-6 lg:grid-cols-6">
            <Card title={t('Languages asked')} sub={t('Share of these jobs whose ad requires the language')} className="lg:col-span-2">
              <Bars total={d.jobs} bars={[
                { key: 'fr', name: t('French'), jobs: d.fr }, { key: 'de', name: t('German'), jobs: d.de }, { key: 'en', name: t('English'), jobs: d.en },
                { key: 'en-only', name: t('English only or none'), jobs: d.english_only }]} highest={1} />
            </Card>
            <Card title={t('Platforms named')} sub={t('Cloud and data platforms the ads name')} className="lg:col-span-2">
              <Bars total={d.jobs} bars={d.stacks.map(s => ({ key: s.name, name: s.name, jobs: s.jobs }))} highest={1} />
            </Card>
            <Card title={t('Main technical skills')} sub={t('Share of {jobs} with a description', { jobs: plural(d.jobs, 'job') })} className="lg:col-span-2">
              <Bars ranks bars={d.top.skills.map(x => ({ key: x.id, name: x.name, jobs: x.jobs }))} total={d.jobs} highest={1} />
            </Card>
            <Card title={t('Main tools')} sub={t('Products and libraries')} className="lg:col-span-2">
              <Bars ranks bars={d.top.tools.map(x => ({ key: x.id, name: x.name, jobs: x.jobs }))} total={d.jobs} highest={1} />
            </Card>
            <Card title={t('Main methods')} sub={t('Practices and disciplines')} className="lg:col-span-2">
              <Bars ranks bars={d.top.methods.map(x => ({ key: x.id, name: x.name, jobs: x.jobs }))} total={d.jobs} highest={1} />
            </Card>
            <Card title={t('Certifications named')} sub={t('Named as a requirement or an advantage')} className="lg:col-span-2">
              <Bars total={d.jobs} bars={d.certifications.map(c => ({ key: c.name, name: c.vendor ? `${c.name} · ${c.vendor}` : c.name, jobs: c.jobs }))} highest={1} empty={t('No certification named.')} />
            </Card>
            <Card title={t('Employers')} sub={t('{jobs} in {n} employers, the most jobs first', { jobs: plural(d.jobs, 'job'), n: d.employers.length })} className="lg:col-span-6">
              <EmployerList employers={d.employers} scope={{ field, country }} />
            </Card>
          </div>) : <div className="card py-12 text-center text-sm text-muted">{t('No job matches these filters. Remove one or choose a longer period.')}</div>}
        </Loaded>
      </div>
    </div>
  )
}

const JOBS_PER_STEP = 10

function EmployerList({ employers, scope }: { employers: Employer[]; scope: { field: Field; country: Country } }) {
  return <ul className="divide-y divide-line">{employers.map(e => <EmployerRow key={e.id} employer={e} scope={scope} />)}</ul>
}

/** One employer; a click shows its jobs in the chosen field and country, the best fit first. */
function EmployerRow({ employer: e, scope }: { employer: Employer; scope: { field: Field; country: Country } }) {
  const [open, setOpen] = useState(false)
  const [limit, setLimit] = useState(JOBS_PER_STEP)
  const filter = onlyFilters(useSearch({ from: '__root__' }))
  const jobs = useQuery({ queryKey: ['employer-jobs', e.id, filter, scope, limit], enabled: open, placeholderData: keepPreviousData,
                          queryFn: () => api.jobs({ ...filter, ...scope, company_id: e.id, sort: 'fit', limit }) })
  const kinds = [['skills', t('Skills')], ['tools', t('Tools')], ['methods', t('Methods')]] as const
  return (
    <li>
      <button aria-expanded={open} title={open ? t('Hide the jobs') : t('Show the jobs')} onClick={() => setOpen(!open)}
              className="grid w-full gap-x-6 gap-y-1 py-3 text-left hover:bg-surface-2 md:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
        <span className="flex min-w-0 items-start gap-2">
          <Icon name="down" className={`mt-0.5 size-4 shrink-0 text-muted transition-transform ${open ? '' : '-rotate-90'}`} />
          <span className="min-w-0"><span className="block truncate text-sm font-medium">{e.name}</span>
            <span className="sub block truncate">{industryName(e.industry)} · {plural(e.jobs, 'job')}{e.qualified + e.stretch ? ` · ${t('{n} within reach', { n: e.qualified + e.stretch })}` : ''}</span></span>
        </span>
        <span className="flex flex-wrap items-center gap-x-4 gap-y-1 pl-6 text-xs text-muted md:pl-0">
          {(['fr', 'de', 'en'] as const).filter(l => e[l]).map(l => <span key={l}>{{ fr: t('French'), de: t('German'), en: t('English') }[l]} {percent(e[l], e.jobs)}</span>)}
          {e.stacks.map(s => <span key={s.name} className="text-market-text">{s.name} {s.jobs}</span>)}
        </span>
      </button>
      {open && (
        <div className="mb-3 ml-6 border-l border-line pl-4">
          <dl className="grid gap-x-6 gap-y-1 py-2 text-xs text-muted md:grid-cols-3">{kinds.map(([key, label]) => e.top[key].length > 0 && (
            <div key={key}><dt className="font-mono uppercase tracking-wide text-faint">{label}</dt><dd>{e.top[key].map(x => `${x.name} ${x.jobs}`).join(' · ')}</dd></div>))}</dl>
          <Loaded query={jobs}>{d => (
            <>
              <ul className="divide-y divide-line">{d.jobs.map(j => <JobCard key={j.id} job={j} />)}</ul>
              {d.total > d.jobs.length && <button className="btn-light mt-2" onClick={() => setLimit(limit + JOBS_PER_STEP)}>{t('Show more')} ({d.jobs.length}/{d.total})</button>}
            </>)}
          </Loaded>
        </div>)}
    </li>
  )
}
