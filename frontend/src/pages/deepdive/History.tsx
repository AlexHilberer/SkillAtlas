import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api, type History, type JobQuery } from '../../api'
import { HistoryLine, monthYear } from '../../charts/HistoryLine'
import { SpanSlider, type Span } from '../../charts/SpanSlider'
import { Card, Loaded } from '../../components/ui'
import { day, plural, shortDay } from '../../format'
import { useSelection, type Period } from './selection'

const RANGES = [1, 3, 5, 10]
const SETTLE_MS = 250

export function HistoryTab({ filter: { days: _days, ...filter } }: { filter: JobQuery }) {
  const s = useSelection()
  const { years, setYears } = s
  const { s_from: _from, s_to: _to, ...selection } = s.query
  const params = { ...filter, ...selection, years }
  const query = useQuery({ queryKey: ['history', params], queryFn: () => api.history(params), placeholderData: keepPreviousData })
  return (
    <Card title="Number of postings over the years" sub="Follows your filters and your selection, except the period. Move the handles to select a span for all tabs."
          actions={<div className="flex" role="group" aria-label="Time span">{RANGES.map(y => (
            <button key={y} aria-pressed={y === years} onClick={() => { s.setPeriod(undefined); setYears(y) }} className={`-ml-px border px-3 py-1.5 font-mono text-xs ${y === years ? 'z-10 border-market-text text-ink' : 'border-line text-muted hover:text-ink'}`}>{plural(y, 'year')}</button>))}</div>}>
      <Loaded query={query}>{h => <Content key={`${h.step}${h.points.length}`} h={h} compare={s.picks.length > 0} />}</Loaded>
    </Card>
  )
}

/** The last day of the week or month that starts on this day. */
function endOf(start: string, step: History['step']) {
  const d = new Date(`${start}T00:00:00Z`)
  if (step === 'month') { d.setUTCMonth(d.getUTCMonth() + 1); d.setUTCDate(0) } else d.setUTCDate(d.getUTCDate() + 6)
  return d.toISOString().slice(0, 10)
}

function Content({ h, compare }: { h: History; compare: boolean }) {
  const { period, setPeriod } = useSelection()
  const last = h.points.length - 1
  const chosen: Span = period ? [Math.max(0, h.points.findIndex(p => p.date >= period.from)), Math.max(0, h.points.findLastIndex(p => p.date <= period.to))] : [0, last]
  const [moving, setMoving] = useState<Span>()  // only a handle that rests starts a query
  const [from, to] = moving ?? chosen
  const name = (i: number) => h.step === 'month' ? monthYear(h.points[i].date) : `${shortDay(h.points[i].date)} ${h.points[i].date.slice(0, 4)}`
  const asPeriod = ([a, b]: Span): Period | undefined => a === 0 && b === last ? undefined
    : { from: h.points[a].date, to: endOf(h.points[b].date, h.step), label: a === b ? h.step === 'week' ? `Week of ${name(a)}` : name(a) : `${name(a)} – ${name(b)}` }
  useEffect(() => {
    if (!moving) return
    const timer = setTimeout(() => { setPeriod(asPeriod(moving)); setMoving(undefined) }, SETTLE_MS)
    return () => clearTimeout(timer)
  })
  return (
    <>
      <HistoryLine history={h} compare={compare} onPoint={i => setPeriod(from === i && to === i ? undefined : asPeriod([i, i]))} onBlank={() => setPeriod(undefined)} />
      <div className="ml-11 mr-4 mt-2"><SpanSlider values={h.points.map(p => p.jobs)} span={[from, to]} onSpan={setMoving} label={name} /></div>
      <p className="sub mt-3 flex flex-wrap justify-between gap-x-6"><span>{h.tracking_since && `Daily collection started on ${day(h.tracking_since)}. The curve fills up from there, because job boards don't keep old ads.`}</span><output className="num">{name(from)} – {name(to)}</output></p>
    </>
  )
}
