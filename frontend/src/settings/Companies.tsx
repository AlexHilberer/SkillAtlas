import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { api, type CompanyDetail, type Override } from '../api'
import { Card, Empty, ErrorText, Loaded, Select } from '../components/ui'
import { plural, safeUrl } from '../format'

const SOURCE: Record<string, string> = { manual: 'set by you', llm: 'guessed by the model', source: 'from the job board', name: 'from the company name' }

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
      <p className="text-sm text-muted">Open a company to correct or complete its details.</p>
      <div className="card flex flex-wrap items-end gap-3">
        <label className="label">Name<input className="input" type="search" value={q} onChange={e => setQ(e.target.value)} /></label>
        <Select label="Industry" value={industry} onChange={setIndustry} options={[['none', 'Not set'], ...(query.data?.industries ?? []).map(i => [i, i] as [string, string])]} />
      </div>
      <Loaded query={query}>{d => d.companies.length ? (
        <div className="card overflow-x-auto"><table className="tbl"><thead><tr><th>Company</th><th>Industry</th><th>Cities</th><th>Size</th><th className="!text-right">Jobs</th></tr></thead>
          <tbody>{d.companies.map(c => (
            <tr key={c.id}><td><button className="link text-left" onClick={() => onOpen(c.id)}>{c.name}</button></td>
              <td>{c.industry ?? <span className="text-market-text">Not set</span>}{c.industry && c.industry_source === 'llm' && <span className="sub block">{SOURCE.llm}</span>}</td>
              <td>{c.cities?.filter(x => x !== 'Unspecified').join(', ') || '–'}</td><td>{c.size ?? '–'}</td><td className="text-right">{c.jobs}</td></tr>))}
          </tbody></table></div>) : <div className="card"><Empty>No company matches.</Empty></div>}
      </Loaded>
    </>
  )
}

function Detail({ id, onOpen }: { id: number; onOpen: (id: number | undefined) => void }) {
  const query = useQuery({ queryKey: ['company', id], queryFn: () => api.company(id) })
  return <Loaded query={query}>{c => (
    <div className="grid gap-5">
      <div><button className="link text-sm" onClick={() => onOpen(undefined)}>← All companies</button><h3 className="mt-2 num text-2xl">{c.name}</h3>
        <p className="text-sm text-muted">{c.industry ? `${c.industry}, ${SOURCE[c.industry_source ?? 'source']}` : 'Industry not set'}</p></div>
      <Edit key={c.id} c={c} />
          <Card title="About">
            <p className="text-sm">{c.description ?? <span className="text-muted">The job boards gave no description.</span>}</p>
            {safeUrl(c.website) && <a href={safeUrl(c.website)} target="_blank" rel="noreferrer" className="link mt-2 block break-all text-sm">{c.website}</a>}
            {c.revenue && <p className="mt-2 text-sm"><span className="text-muted">Revenue: </span>{c.revenue}</p>}
          </Card>
          <Card title="Skills it asks for">{c.skills.length ? <ul className="flex flex-wrap gap-1.5">{c.skills.map(s => <li key={s.name} className="chip">{s.name}<span className="text-muted">{plural(s.jobs, 'job')}</span></li>)}</ul> : <Empty>None found yet.</Empty>}</Card>
      <Merge c={c} onDone={onOpen} />
    </div>)}</Loaded>
}

const FIELDS: [keyof Override, string][] = [['name', 'Name'], ['size', 'Size'], ['website', 'Website'], ['address', 'Address']]

function Edit({ c }: { c: CompanyDetail }) {
  const [draft, setDraft] = useState<Override>(c.override)
  const industries = useQuery({ queryKey: ['companies', '', undefined], queryFn: () => api.companies({}) }).data?.industries ?? []
  const qc = useQueryClient()
  const save = useMutation({ mutationFn: () => api.saveCompany(c.id, draft), onSuccess: () => qc.invalidateQueries() })
  return (
    <form onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate() }}>
      <Card title="Your details" sub="They take priority and are never overwritten. Leave a field empty to use the scraped value.">
        <div className="grid gap-3">
          <Select label="Industry" value={draft.industry ?? undefined} onChange={v => setDraft({ ...draft, industry: v ?? null })} all={`Scraped: ${c.scraped.industry ?? 'none'}`} options={industries.map(i => [i, i])} />
          {FIELDS.map(([key, label]) => (
            <label key={key} className="label">{label}<input className="input" value={draft[key] ?? ''} placeholder={c.scraped[key] ?? 'Not known'} onChange={e => setDraft({ ...draft, [key]: e.target.value })} /></label>))}
          <label className="label">Notes<textarea className="input min-h-20" value={draft.notes ?? ''} onChange={e => setDraft({ ...draft, notes: e.target.value })} /></label>
        </div>
        <div className="mt-4 flex items-center gap-3"><button className="btn" disabled={save.isPending}>Save</button>{save.isSuccess && <span role="status" className="text-sm text-you-text">Saved</span>}<ErrorText error={save.error} /></div>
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
    <Card title="Same company under another name?" sub={`Known spellings: ${c.aliases.join(', ')}`}>
      <div className="flex flex-wrap items-end gap-2">
        <Select label="Merge into" value={target} onChange={setTarget} all="Choose a company" options={all.filter(x => x.id !== c.id).sort((a, b) => a.name.localeCompare(b.name)).map(x => [x.id, x.name])} />
        <button className="btn-light" disabled={!other || merge.isPending}
                onClick={() => { if (confirm(`Move all jobs of ${c.name} to ${other!.name}? This cannot be undone.`)) merge.mutate() }}>Merge</button>
      </div><ErrorText error={merge.error} />
    </Card>
  )
}
