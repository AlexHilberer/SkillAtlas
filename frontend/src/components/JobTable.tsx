import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type Job, type JobQuery, type SelectionQuery } from '../api'
import { day, industryName, levelNote, siteName } from '../format'
import { useChange } from '../navigation'
import { Score } from './Score'
import { Card, Loaded, QualificationBadge, Select } from './ui'

const PAGE = 25
const SORTS = { fit: 'Fit', score: 'Score', posted: 'Posted', title: 'Job', company: 'Company' }

/** Every job behind the charts above. Give it a key per filter, so that it starts on the first page again. */
export function JobTable({ filter }: { filter: JobQuery & SelectionQuery }) {
  const [text, setText] = useState('')
  const [q, setQ] = useState('')
  const [sort, setSort] = useState('fit')
  const [offset, setOffset] = useState(0)
  const change = useChange()
  const params = { ...filter, q, sort, offset, limit: PAGE }
  const query = useQuery({ queryKey: ['jobs', params], queryFn: () => api.jobs(params), placeholderData: keepPreviousData })
  const first = <T,>(set: (v: T) => void) => (v: T) => { set(v); setOffset(0) }
  const head = (key: string, label: string, className = '') => (
    <th className={className} aria-sort={sort === key ? 'other' : undefined}><button className={`hover:text-ink ${sort === key ? 'text-market-text' : ''}`} title={`Sort by ${label.toLowerCase()}`} onClick={() => first(setSort)(key)}>{label}{sort === key && ' ↓'}</button></th>)
  const place = (j: Job) => j.cities?.map(c => c === 'Unspecified' ? 'Not stated' : c).join(', ') ?? '–'
  return (
    <Card title="All jobs" sub="Open a job to read it, mark it as inactive or go to the original ad" actions={
      <div className="flex flex-wrap items-end gap-3">
        <form onSubmit={e => { e.preventDefault(); first(setQ)(text) }}><label className="label">Title or company<input className="input" type="search" value={text} placeholder="Press Enter to search" onChange={e => { setText(e.target.value); if (!e.target.value) first(setQ)('') }} /></label></form>
        <span className="md:hidden"><Select label="Sort by" value={sort} onChange={v => first(setSort)(v ?? 'fit')} options={Object.entries(SORTS)} all={null} /></span>
      </div>}>
      <Loaded query={query}>{d => (
        <>
          <div className="hidden overflow-x-auto md:block"><table className="tbl"><thead><tr>{head('score', 'Score')}{head('title', 'Job')}{head('company', 'Company')}<th>Industry</th><th>Place</th>{head('posted', 'Posted')}<th>Source</th>{head('fit', 'Fit')}</tr></thead>
            <tbody>{d.jobs.map(j => (
              <tr key={j.id} className="cursor-pointer hover:bg-surface-2" onClick={() => change({ job: j.id })}>
                <td className="w-14 !py-1.5"><Score score={j.score} size="sm" /></td>
                <td className="min-w-56"><button className="text-left font-medium hover:underline" onClick={e => { e.stopPropagation(); change({ job: j.id }) }}>{j.title}</button>{j.status === 'retired' && <span className="ml-2 text-xs text-unfit-text">Inactive</span>}</td>
                <td className="min-w-36">{j.company ?? '–'}</td><td className="min-w-32">{industryName(j.industry)}</td><td>{place(j)}</td><td className="whitespace-nowrap">{day(j.posted_on)}</td>
                <td>{j.sites.map(siteName).join(', ')}</td>
                <td><QualificationBadge value={j.qualification} />{levelNote(j) && <span className="sub mt-1 block whitespace-nowrap">{levelNote(j)}</span>}</td></tr>))}</tbody></table></div>
          <ul className="divide-y divide-line md:hidden">{d.jobs.map(j => (
            <li key={j.id}><button className="flex w-full items-start gap-3 py-3 text-left" onClick={() => change({ job: j.id })}>
              <Score score={j.score} size="sm" />
              <span className="min-w-0 flex-1"><span className="block font-medium leading-snug">{j.title}{j.status === 'retired' && <span className="ml-2 text-xs text-unfit-text">Inactive</span>}</span>
                <span className="mt-0.5 block text-sm text-muted">{j.company ?? '–'} · {industryName(j.industry)}</span>
                <span className="mt-0.5 block text-xs text-muted">{place(j)} · {day(j.posted_on)}</span>
                <span className="mt-1.5 flex flex-wrap items-center gap-2"><QualificationBadge value={j.qualification} />{levelNote(j) && <span className="sub">{levelNote(j)}</span>}</span></span>
            </button></li>))}</ul>
          {!d.jobs.length && <p className="py-8 text-center text-sm text-muted">No job matches.</p>}
          {d.total > 0 && <div className="mt-4 flex items-center justify-between gap-3 text-sm">
            <button className="btn-light" disabled={!offset} onClick={() => setOffset(offset - PAGE)}>Previous</button>
            <span className="text-muted">{offset + 1}–{Math.min(offset + PAGE, d.total)} of {d.total}</span>
            <button className="btn-light" disabled={offset + PAGE >= d.total} onClick={() => setOffset(offset + PAGE)}>Next</button></div>}
        </>)}
      </Loaded>
    </Card>
  )
}
