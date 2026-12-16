import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type JobQuery, type SelectionQuery, type Status } from '../api'
import { day, siteName, STATUS } from '../format'
import { useChange } from '../navigation'
import { Card, Loaded, QualificationBadge, Select } from './ui'

const PAGE = 25

/** Every job behind the charts above. Give it a key per filter, so that it starts on the first page again. */
export function JobTable({ filter }: { filter: JobQuery & SelectionQuery }) {
  const [text, setText] = useState('')
  const [q, setQ] = useState('')
  const [status, setStatus] = useState<string>()
  const [sort, setSort] = useState('fit')
  const [offset, setOffset] = useState(0)
  const change = useChange()
  const params = { ...filter, q, status: status as Status | undefined, sort, offset, limit: PAGE }
  const query = useQuery({ queryKey: ['jobs', params], queryFn: () => api.jobs(params), placeholderData: keepPreviousData })
  const first = <T,>(set: (v: T) => void) => (v: T) => { set(v); setOffset(0) }
  const head = (key: string, label: string, className = '') => (
    <th className={className} aria-sort={sort === key ? 'other' : undefined}><button className={`hover:text-ink ${sort === key ? 'text-market-text' : ''}`} title={`Sort by ${label.toLowerCase()}`} onClick={() => first(setSort)(key)}>{label}{sort === key && ' ↓'}</button></th>)
  return (
    <Card title="All jobs" sub="Open a job to read it, retire it or go to the original ad" actions={
      <div className="flex flex-wrap items-end gap-3">
        <form onSubmit={e => { e.preventDefault(); first(setQ)(text) }}><label className="label">Title or company<input className="input" type="search" value={text} placeholder="Press Enter to search" onChange={e => { setText(e.target.value); if (!e.target.value) first(setQ)('') }} /></label></form>
        <Select label="Status" value={status} onChange={first(setStatus)} options={Object.entries(STATUS).map(([k, v]) => [k, v.label])} />
      </div>}>
      <Loaded query={query}>{d => (
        <>
          <div className="overflow-x-auto"><table className="tbl"><thead><tr>{head('title', 'Job')}{head('company', 'Company')}<th>Place</th>{head('posted', 'Posted')}<th>Source</th><th>Status</th>{head('fit', 'Fit')}{head('score', 'Score', '!text-right')}</tr></thead>
            <tbody>{d.jobs.map(j => (
              <tr key={j.id} className="cursor-pointer hover:bg-surface-2" onClick={() => change({ job: j.id })}>
                <td className="min-w-56"><button className="text-left font-medium hover:underline" onClick={e => { e.stopPropagation(); change({ job: j.id }) }}>{j.title}</button></td>
                <td className="min-w-36">{j.company ?? '–'}</td><td>{j.cities?.map(c => c === 'Unspecified' ? 'Not stated' : c).join(', ') ?? '–'}</td><td className="whitespace-nowrap">{day(j.posted_on)}</td>
                <td>{j.sites.map(siteName).join(', ')}</td><td title={STATUS[j.status].hint} className={j.status === 'open' ? '' : 'text-faint'}>{STATUS[j.status].label}</td>
                <td><QualificationBadge value={j.qualification} /></td><td className="text-right font-medium">{j.score ?? '–'}</td></tr>))}</tbody></table></div>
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
