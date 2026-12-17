import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { api, type CompanyDetail, type Override } from '../api'
import { Card, Empty, ErrorText, Loaded, Select } from '../components/ui'
import { industryName, plural, safeUrl } from '../format'
import { t } from '../i18n'

const SOURCE: Record<string, string> = { manual: t('set by you'), llm: t('guessed by the model'), source: t('from the job board'), name: t('from the company name') }

export function Companies() {
  const [open, setOpen] = useState<number>()
  return open === undefined ? <List onOpen={setOpen} /> : <Detail id={open} onOpen={setOpen} />
}

function List({ onOpen }: { onOpen: (id: number) => void }) {
  const [q, setQ] = useState('')
  const [industry, setIndustry] = useState<string>()
  const query = useQuery({ queryKey: ['companies', q, industry], queryFn: () => api.companies({ q, industry }), placeholderData: keepPreviousData })
  return (
    <>
      <p className="text-sm text-muted">{t('Open a company to correct or complete its details.')}</p>
      <div className="card flex flex-wrap items-end gap-3">
        <label className="label">{t('Name')}<input className="input" type="search" value={q} onChange={e => setQ(e.target.value)} /></label>
        <Select label={t('Industry')} value={industry} onChange={setIndustry} options={[['none', t('Not set')], ...(query.data?.industries ?? []).map(i => [i, industryName(i)] as [string, string])]} />
      </div>
      <Loaded query={query}>{d => d.companies.length ? (
        <div className="card min-w-0 overflow-x-auto"><table className="tbl"><thead><tr><th>{t('Company')}</th><th>{t('Industry')}</th><th className="hidden sm:table-cell">{t('Cities')}</th><th className="hidden sm:table-cell">{t('Size')}</th><th className="!text-right">{t('Jobs')}</th></tr></thead>
          <tbody>{d.companies.map(c => (
            <tr key={c.id}><td><button className="link text-left" onClick={() => onOpen(c.id)}>{c.name}</button></td>
              <td>{c.industry ? industryName(c.industry) : <span className="text-market-text">{t('Not set')}</span>}{c.industry && c.industry_source === 'llm' && <span className="sub block">{SOURCE.llm}</span>}</td>
              <td className="hidden sm:table-cell">{c.cities?.filter(x => x !== 'Unspecified').join(', ') || '–'}</td><td className="hidden sm:table-cell">{c.size ?? '–'}</td><td className="text-right">{c.jobs}</td></tr>))}
          </tbody></table></div>) : <div className="card"><Empty>{t('No company matches.')}</Empty></div>}
      </Loaded>
    </>
  )
}

function Detail({ id, onOpen }: { id: number; onOpen: (id: number | undefined) => void }) {
  const query = useQuery({ queryKey: ['company', id], queryFn: () => api.company(id) })
  return <Loaded query={query}>{c => (
    <div className="grid gap-5">
      <div><button className="link text-sm" onClick={() => onOpen(undefined)}>{t('← All companies')}</button><h3 className="mt-2 num text-2xl">{c.name}</h3>
        <p className="text-sm text-muted">{c.industry ? `${industryName(c.industry)}, ${SOURCE[c.industry_source ?? 'source']}` : t('Industry not set')}</p></div>
      <Edit key={c.id} c={c} />
          <Card title={t('About')}>
            <p className="text-sm">{c.description ?? <span className="text-muted">{t('The job boards gave no description.')}</span>}</p>
            {safeUrl(c.website) && <a href={safeUrl(c.website)} target="_blank" rel="noreferrer" className="link mt-2 block break-all text-sm">{c.website}</a>}
            {c.revenue && <p className="mt-2 text-sm"><span className="text-muted">{t('Revenue: ')}</span>{c.revenue}</p>}
          </Card>
          <Card title={t('Skills it asks for')}>{c.skills.length ? <ul className="flex flex-wrap gap-1.5">{c.skills.map(s => <li key={s.name} className="chip">{s.name}<span className="text-muted">{plural(s.jobs, 'job')}</span></li>)}</ul> : <Empty>{t('None found yet.')}</Empty>}</Card>
      <Merge c={c} onDone={onOpen} />
    </div>)}</Loaded>
}

const FIELDS: [keyof Override, string][] = [['name', t('Name')], ['size', t('Size')], ['website', t('Website')], ['address', t('Address')]]

function Edit({ c }: { c: CompanyDetail }) {
  const [draft, setDraft] = useState<Override>(c.override)
  const industries = useQuery({ queryKey: ['companies', '', undefined], queryFn: () => api.companies({}) }).data?.industries ?? []
  const qc = useQueryClient()
  const save = useMutation({ mutationFn: () => api.saveCompany(c.id, draft), onSuccess: () => qc.invalidateQueries() })
  return (
    <form onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate() }}>
      <Card title={t('Your details')} sub={t('They take priority and are never overwritten. Leave a field empty to use the scraped value.')}>
        <div className="grid gap-3">
          <Select label={t('Industry')} value={draft.industry ?? undefined} onChange={v => setDraft({ ...draft, industry: v ?? null })} all={t('Scraped: {value}', { value: c.scraped.industry ? industryName(c.scraped.industry) : t('none') })} options={industries.map(i => [i, industryName(i)])} />
          {FIELDS.map(([key, label]) => (
            <label key={key} className="label">{label}<input className="input" value={draft[key] ?? ''} placeholder={c.scraped[key] ?? t('Not known')} onChange={e => setDraft({ ...draft, [key]: e.target.value })} /></label>))}
          <label className="label">{t('Notes')}<textarea className="input min-h-20" value={draft.notes ?? ''} onChange={e => setDraft({ ...draft, notes: e.target.value })} /></label>
        </div>
        <div className="mt-4 flex items-center gap-3"><button className="btn" disabled={save.isPending}>{t('Save')}</button>{save.isSuccess && <span role="status" className="text-sm text-you-text">{t('Saved')}</span>}<ErrorText error={save.error} /></div>
      </Card>
    </form>
  )
}

function Merge({ c, onDone }: { c: CompanyDetail; onDone: (id: number) => void }) {
  const [target, setTarget] = useState<string>()
  const all = useQuery({ queryKey: ['companies', '', undefined], queryFn: () => api.companies({}) }).data?.companies ?? []
  const qc = useQueryClient()
  const other = all.find(x => String(x.id) === target)
  const merge = useMutation({ mutationFn: () => api.mergeCompanies(Number(target), c.id),
    onSuccess: () => { onDone(Number(target)); void qc.invalidateQueries() } })
  return (
    <Card title={t('Same company under another name?')} sub={t('Known spellings: {names}', { names: c.aliases.join(', ') })}>
      <div className="flex flex-wrap items-end gap-2">
        <Select label={t('Merge into')} value={target} onChange={setTarget} all={t('Choose a company')} options={all.filter(x => x.id !== c.id).sort((a, b) => a.name.localeCompare(b.name)).map(x => [x.id, x.name])} />
        <button className="btn-light" disabled={!other || merge.isPending}
                onClick={() => { if (confirm(t('Move all jobs of {from} to {to}? This cannot be undone.', { from: c.name, to: other!.name }))) merge.mutate() }}>{t('Merge')}</button>
      </div><ErrorText error={merge.error} />
    </Card>
  )
}
