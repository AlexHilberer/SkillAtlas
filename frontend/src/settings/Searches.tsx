import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { api, type SearchLocation } from '../api'
import { Icon } from '../components/Icon'
import { Card, ErrorText, Loaded, Select } from '../components/ui'
import { countryName, dateTime, plural, siteName, size } from '../format'
import { t } from '../i18n'

const COUNTRIES = ['germany', 'luxembourg', 'france', 'belgium', 'netherlands', 'austria', 'switzerland'].map(c => [c, countryName(c[0].toUpperCase() + c.slice(1))] as [string, string])
const BOARDS = ['linkedin', 'indeed', 'glassdoor', 'jobslu', 'stepstone', 'moovijob']
const NEW: Omit<SearchLocation, 'id'> = { name: '', linkedin_location: '', indeed_country: 'germany', indeed_location: '', radius_km: 40, enabled: true, sites: ['linkedin', 'indeed', 'glassdoor'] }

export function SearchSettings() {
  const query = useQuery({ queryKey: ['searches'], queryFn: api.searches })
  const qc = useQueryClient()
  const done = { onSuccess: (d: Awaited<ReturnType<typeof api.searches>>) => qc.setQueryData(['searches'], d) }
  const save = useMutation({ mutationFn: (v: { kind: 'roles' | 'locations'; id: number | null; body: unknown }) => api.saveSearch(v.kind, v.id, v.body), ...done })
  const remove = useMutation({ mutationFn: (v: { kind: 'roles' | 'locations'; id: number }) => api.deleteSearch(v.kind, v.id), ...done })
  const [term, setTerm] = useState('')
  const [place, setPlace] = useState(NEW)
  const addRole = (e: FormEvent) => { e.preventDefault(); save.mutate({ kind: 'roles', id: null, body: { term } }, { onSuccess: () => setTerm('') }) }
  const addPlace = (e: FormEvent) => {
    e.preventDefault()
    save.mutate({ kind: 'locations', id: null, body: { ...place, indeed_location: place.indeed_location || null } }, { onSuccess: () => setPlace(NEW) })
  }
  const active = (list: { enabled: boolean; sites: string[] }[] = [], board: string) => list.filter(x => x.enabled && x.sites.includes(board)).length
  const counts = BOARDS.map(b => `${siteName(b)} ${active(query.data?.roles, b) * active(query.data?.locations, b)}`).join(', ')
  return (
    <>
      <LastRun />
      {query.data && <p className="text-sm text-muted">{t('Searches per run: {counts}. A job board searches an active term at an active place if both selected it.', { counts })}</p>}
      <ErrorText error={save.error ?? remove.error} />
      <Loaded query={query}>{d => (
        <div className="grid gap-5">
          <Card title={t('Search terms')} sub={t('Used to find ads and to filter. New terms start with the next run.')}>
            <ul className="divide-y divide-line">{d.roles.map(r => (
              <Entry key={r.id} name={r.term} enabled={r.enabled} boards={{ chosen: r.sites, onChange: sites => save.mutate({ kind: 'roles', id: r.id, body: { ...r, sites } }) }} onToggle={() => save.mutate({ kind: 'roles', id: r.id, body: { ...r, enabled: !r.enabled } })} onDelete={() => remove.mutate({ kind: 'roles', id: r.id })} />))}</ul>
            <form onSubmit={addRole} className="mt-3 flex items-end gap-2"><label className="label flex-1">{t('New search term')}<input className="input" required minLength={2} value={term} onChange={e => setTerm(e.target.value)} placeholder={t('For example Cloud Architect')} /></label><button className="btn" disabled={save.isPending}>{t('Add')}</button></form>
          </Card>
          <Card title={t('Places')}>
            <ul className="divide-y divide-line">{d.locations.map(l => (
              <Entry key={l.id} name={l.name} detail={t('LinkedIn: {linkedin}. Indeed, Glassdoor and StepStone: {indeed}, {km} km', { linkedin: l.linkedin_location, indeed: l.indeed_location ?? t('whole country'), km: l.radius_km })} enabled={l.enabled}
                     boards={{ chosen: l.sites, onChange: sites => save.mutate({ kind: 'locations', id: l.id, body: { ...l, sites } }) }} onToggle={() => save.mutate({ kind: 'locations', id: l.id, body: { ...l, enabled: !l.enabled } })} onDelete={() => remove.mutate({ kind: 'locations', id: l.id })} />))}</ul>
            <form onSubmit={addPlace} className="mt-3 grid gap-2 sm:grid-cols-2">
              <label className="label">{t('Name')}<input className="input" required minLength={2} value={place.name} onChange={e => setPlace({ ...place, name: e.target.value })} placeholder="Trier" /></label>
              <label className="label">{t('Place on LinkedIn')}<input className="input" required minLength={2} value={place.linkedin_location} onChange={e => setPlace({ ...place, linkedin_location: e.target.value })} placeholder="Trier, Germany" /></label>
              <Select label={t('Country on Indeed and Glassdoor')} all={null} value={place.indeed_country} onChange={v => setPlace({ ...place, indeed_country: v ?? 'germany' })} options={COUNTRIES} />
              <label className="label">{t('Town on Indeed and Glassdoor (empty: whole country)')}<input className="input" value={place.indeed_location ?? ''} onChange={e => setPlace({ ...place, indeed_location: e.target.value })} placeholder="Trier" /></label>
              <label className="label">{t('Radius in km')}<input className="input" type="number" min={0} max={200} value={place.radius_km} onChange={e => setPlace({ ...place, radius_km: Number(e.target.value) })} /></label>
              <button className="btn self-end" disabled={save.isPending}>{t('Add place')}</button>
            </form>
          </Card>
        </div>)}
      </Loaded>
    </>
  )
}

/** Without this nobody would notice that a job board blocks everything. */
function LastRun() {
  const h = useQuery({ queryKey: ['health'], queryFn: api.health }).data
  if (!h) return null
  const troubled = Object.entries(h.run?.sites ?? {}).filter(([, s]) => s.problems.length)
  return (
    <Card title={t('Last run')} className="mb-5" sub={t('{tokens} tokens used so far, database {size}', { tokens: h.llm_tokens + h.embedding_tokens, size: size(h.database_bytes) })}>
      {!h.run ? <p className="text-sm text-muted">{t('No finished run yet.')}</p> : (
        <div className="space-y-1 text-sm">
          <p>{dateTime(h.run.started_at)}, {plural(h.run.new_jobs, 'new job')}</p>
          {h.run.error && <p className="text-bad">{h.run.error === 'interrupted' ? t('The run was stopped before it finished.') : h.run.error}</p>}
          {!h.run.error && !troubled.length && <p className="text-you-text">{t('No problems.')}</p>}
          {troubled.map(([site, s]) => <details key={site}><summary className="text-market-text">{t('{site}: {n} of {total} searches were incomplete', { site: siteName(site), n: s.problems.length, total: s.searches })}</summary>
            <ul className="sub mt-1 space-y-0.5 pl-4"><li>{t('The next run covers the same period again.')}</li>{s.problems.map(p => <li key={p}>{p}</li>)}</ul></details>)}
        </div>)}
    </Card>
  )
}

function Entry({ name, detail, enabled, boards, onToggle, onDelete }: { name: string; detail?: string; enabled: boolean; boards?: { chosen: string[]; onChange: (sites: string[]) => void }; onToggle: () => void; onDelete: () => void }) {
  return (
    <li className="flex items-center gap-3 py-2 text-sm">
      <div className="min-w-0 flex-1">
        <label className="flex items-center gap-3"><input type="checkbox" className="size-4 accent-market" checked={enabled} onChange={onToggle} />
          <span className={enabled ? '' : 'text-muted'}>{name}{detail && <span className="sub block">{detail}</span>}</span></label>
        {boards && <div className="sub mt-1 flex flex-wrap gap-x-4 gap-y-1 pl-7">{BOARDS.map(b => (
          <label key={b} className="flex items-center gap-1.5"><input type="checkbox" className="size-3.5 accent-market" checked={boards.chosen.includes(b)}
            disabled={boards.chosen.length === 1 && boards.chosen.includes(b)}
            onChange={e => boards.onChange(BOARDS.filter(x => x === b ? e.target.checked : boards.chosen.includes(x)))} />{siteName(b)}</label>))}</div>}
      </div>
      <button className="p-1 text-faint hover:text-ink" aria-label={t('Delete {name}', { name })} onClick={() => { if (confirm(t('Delete the search “{name}”? Collected jobs stay.', { name }))) onDelete() }}><Icon name="trash" /></button>
    </li>
  )
}
