import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useSearch } from '@tanstack/react-router'
import { useState } from 'react'
import { api, type Employers, type Field } from '../api'
import { Bars } from '../components/Bars'
import { Card, Loaded } from '../components/ui'
import { industryName, percent, plural } from '../format'
import { t } from '../i18n'
import { onlyFilters } from '../navigation'

const FIELDS: [Field, string][] = [['all', t('All fields')], ['data', t('Data and AI')], ['platform', t('Cloud and platform')], ['software', t('Software')]]
type Employer = Employers['employers'][number]

/** Employers ranked by their jobs in a field, with what they ask for. Consultancies, staffing agencies and research can be left out. */
export function EmployersPage() {
  const filter = onlyFilters(useSearch({ from: '__root__' }))
  const [field, setField] = useState<Field>('data')
  const [inHouse, setInHouse] = useState(true)
  const query = useQuery({ queryKey: ['employers', filter, field, inHouse], queryFn: () => api.employers({ ...filter, field, in_house: inHouse }), placeholderData: keepPreviousData })
  return (
    <div className="mx-auto max-w-[92rem] px-4 pt-6 md:px-8">
      <h1 className="sr-only">{t('Employers')}</h1>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3 border-b border-line pb-4">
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
            <Card title={t('Certifications named')} sub={t('Named as a requirement or an advantage')} className="lg:col-span-2">
              <Bars total={d.jobs} bars={d.certifications.map(c => ({ key: c.name, name: c.vendor ? `${c.name} · ${c.vendor}` : c.name, jobs: c.jobs }))} highest={1} empty={t('No certification named.')} />
            </Card>
            <Card title={t('Employers')} sub={t('{jobs} in {n} employers, the most jobs first', { jobs: plural(d.jobs, 'job'), n: d.employers.length })} className="lg:col-span-6">
              <EmployerList employers={d.employers} />
            </Card>
          </div>) : <div className="card py-12 text-center text-sm text-muted">{t('No job matches these filters. Remove one or choose a longer period.')}</div>}
        </Loaded>
      </div>
    </div>
  )
}

function EmployerList({ employers }: { employers: Employer[] }) {
  return (
    <ul className="divide-y divide-line">{employers.map(e => (
      <li key={e.id} className="grid gap-x-6 gap-y-1 py-3 md:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
        <div className="min-w-0">
          <h3 className="truncate text-sm font-medium">{e.name}</h3>
          <p className="sub truncate">{industryName(e.industry)} · {plural(e.jobs, 'job')}{e.qualified + e.stretch ? ` · ${t('{n} within reach', { n: e.qualified + e.stretch })}` : ''}</p>
        </div>
        <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
          {(['fr', 'de', 'en'] as const).filter(l => e[l]).map(l => <span key={l}>{{ fr: t('French'), de: t('German'), en: t('English') }[l]} {percent(e[l], e.jobs)}</span>)}
          {e.stacks.map(s => <span key={s.name} className="text-market-text">{s.name} {s.jobs}</span>)}
        </p>
      </li>))}
    </ul>
  )
}
