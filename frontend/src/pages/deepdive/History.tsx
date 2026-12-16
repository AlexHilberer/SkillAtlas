import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type JobQuery } from '../../api'
import { HistoryLine } from '../../charts/HistoryLine'
import { Card, Loaded } from '../../components/ui'
import { day, plural } from '../../format'

const RANGES = [1, 3, 5, 10]

export function HistoryTab({ filter: { days: _days, ...filter } }: { filter: JobQuery }) {
  const [years, setYears] = useState(10)
  const query = useQuery({ queryKey: ['history', filter, years], queryFn: () => api.history(filter, years), placeholderData: keepPreviousData })
  return (
    <Card title="Number of postings over the years" sub="Follows your filters for search term, place, skills and everything else, except the period"
          actions={<div className="flex" role="group" aria-label="Time span">{RANGES.map(y => (
            <button key={y} aria-pressed={y === years} onClick={() => setYears(y)} className={`-ml-px border px-3 py-1.5 font-mono text-xs ${y === years ? 'z-10 border-market-text text-ink' : 'border-line text-muted hover:text-ink'}`}>{plural(y, 'year')}</button>))}</div>}>
      <Loaded query={query}>{h => (
        <>
          <HistoryLine history={h} />
          {h.tracking_since && <p className="sub mt-3">Daily collection started on {day(h.tracking_since)}. The curve fills up from there, because job boards don't keep old ads.</p>}
        </>)}</Loaded>
    </Card>
  )
}
