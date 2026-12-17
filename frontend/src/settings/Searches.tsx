import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type FormEvent } from 'react'
import { api, type SearchLocation } from '../api'
import { Icon } from '../components/Icon'
import { Card, ErrorText, Loaded, Select } from '../components/ui'
import { countryName, dateTime, plural, siteName, size } from '../format'
import { t } from '../i18n'

const COUNTRIES = ['germany', 'luxembourg', 'france', 'belgium', 'netherlands', 'austria', 'switzerland'].map(c => [c, countryName(c[0].toUpperCase() + c.slice(1))] as [string, string])
const BOARDS = ['linkedin', 'indeed', 'glassdoor', 'jobslu', 'stepstone', 'moovijob']
const NEW: Omit<SearchLocation, 'id'> = { name: '', linkedin_location: '', indeed_country: 'germany', indeed_location: '', radius_km: 40, enabled: true, sites: ['linkedin', 'indeed', 'glassdoor'] }

type Kind = 'roles' | 'locations'
type Row = { id: number; enabled: boolean; sites: string[] }
type Notice = { text: string; undo?: () => void }
const NOTICE_SECONDS = 8

export function SearchSettings() {
  const query = useQuery({ queryKey: ['searches'], queryFn: api.searches })
  const qc = useQueryClient()
  const done = { onSuccess: (d: Awaited<ReturnType<typeof api.searches>>) => qc.setQueryData(['searches'], d) }
  const save = useMutation({ mutationFn: (v: { kind: Kind; id: number | null; body: unknown }) => api.saveSearch(v.kind, v.id, v.body), ...done })
  const remove = useMutation({ mutationFn: (v: { kind: Kind; id: number }) => api.deleteSearch(v.kind, v.id), ...done })
  const [term, setTerm] = useState('')
  const [place, setPlace] = useState(NEW)
  const [notice, setNotice] = useState<Notice | null>(null)
  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(null), NOTICE_SECONDS * 1000)
    return () => clearTimeout(timer)
  }, [notice])
  const addRole = (e: FormEvent) => { e.preventDefault(); save.mutate({ kind: 'roles', id: null, body: { term } }, { onSuccess: () => setTerm('') }) }
  const addPlace = (e: FormEvent) => {
    e.preventDefault()
    save.mutate({ kind: 'locations', id: null, body: { ...place, indeed_location: place.indeed_location || null } }, { onSuccess: () => setPlace(NEW) })
  }
  // Saved at once; the banner confirms it and can put the row back as it was.
  const change = (kind: Kind, before: Row, after: Row, text: string) => save.mutate({ kind, id: before.id, body: after }, {
    onSuccess: () => setNotice({ text: t('Saved: {change}', { change: text }), undo: () => save.mutate({ kind, id: before.id, body: before }, { onSuccess: () => setNotice({ text: t('Undone') }) }) }),
  })
  const drop = (kind: Kind, id: number, name: string) => remove.mutate({ kind, id }, { onSuccess: () => setNotice({ text: t('Deleted: {name}', { name }) }) })
  return (
    <>
      {notice && (
        <div role="status" className="sticky top-0 z-20 mb-4 flex items-center gap-3 border border-market/60 bg-surface-2 px-3 py-2 text-sm">
          <Icon name="check" className="size-4 text-you-text" /><span className="flex-1">{notice.text}</span>
          {notice.undo && <button className="link text-xs" onClick={notice.undo}>{t('Undo')}</button>}
          <button className="p-1 text-faint hover:text-ink" aria-label={t('Close')} onClick={() => setNotice(null)}><Icon name="close" className="size-3.5" /></button>
        </div>)}
      <LastRun />
      <ErrorText error={save.error ?? remove.error} />
      <Loaded query={query}>{d => (
        <div className="grid gap-5">
          <Card title={t('Search terms')}>
            <Table kind="roles" rows={d.roles.map(r => ({ row: r, name: r.term }))} onChange={change} onDelete={drop} />
            <form onSubmit={addRole} className="mt-3 flex items-end gap-2"><label className="label flex-1">{t('New search term')}<input className="input" required minLength={2} value={term} onChange={e => setTerm(e.target.value)} placeholder={t('For example Cloud Architect')} /></label><button className="btn" disabled={save.isPending}>{t('Add')}</button></form>
          </Card>
          <Card title={t('Places')}>
            <Table kind="locations" rows={d.locations.map(l => ({ row: l, name: l.name }))} onChange={change} onDelete={drop} />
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

/** One row per term or place, one column per job board. */
function Table<R extends Row>({ kind, rows, onChange, onDelete }: {
  kind: Kind; rows: { row: R; name: string }[]; onChange: (kind: Kind, before: R, after: R, text: string) => void; onDelete: (kind: Kind, id: number, name: string) => void
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr className="text-left font-mono text-xs text-faint">
          <th className="py-2 pr-2 font-normal">{t('Active')}</th><th className="py-2 pr-2 font-normal" />
          {BOARDS.map(b => <th key={b} className="px-1 py-2 text-center text-[11px] font-normal">{siteName(b)}</th>)}<th />
        </tr></thead>
        <tbody className="divide-y divide-line">{rows.map(({ row, name }) => (
          <tr key={row.id}>
            <td className="py-1.5 pr-2"><input type="checkbox" className="size-4 accent-market" aria-label={t('{name} active', { name })} checked={row.enabled}
              onChange={() => onChange(kind, row, { ...row, enabled: !row.enabled }, t(row.enabled ? '{name} inactive' : '{name} active', { name }))} /></td>
            <td className={`py-1.5 pr-2 ${row.enabled ? '' : 'text-muted'}`}>{name}</td>
            {BOARDS.map(b => {
              const on = row.sites.includes(b)
              return <td key={b} className="px-1 py-1.5 text-center"><input type="checkbox" className="size-3.5 accent-market" aria-label={`${name}: ${siteName(b)}`} checked={on}
                disabled={on && row.sites.length === 1}
                onChange={() => onChange(kind, row, { ...row, sites: BOARDS.filter(x => x === b ? !on : row.sites.includes(x)) }, t(on ? '{site} at {name} off' : '{site} at {name} on', { site: siteName(b), name }))} /></td>
            })}
            <td className="py-1.5 text-right"><button className="p-1 text-faint hover:text-ink" aria-label={t('Delete {name}', { name })} onClick={() => { if (confirm(t('Delete the search “{name}”? Collected jobs stay.', { name }))) onDelete(kind, row.id, name) }}><Icon name="trash" /></button></td>
          </tr>))}</tbody>
      </table>
    </div>
  )
}
