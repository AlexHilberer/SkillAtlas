import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api, type History, type JobQuery, type TrendLine, type Trends } from '../../api'
import { HistoryLine, monthYear } from '../../charts/HistoryLine'
import { SkillShifts } from '../../charts/SkillShifts'
import { SpanSlider, type Span } from '../../charts/SpanSlider'
import { WeekRows } from '../../charts/WeekRows'
import { Card, Loaded } from '../../components/ui'
import { day, JOB_TYPES, plural, shortDay } from '../../format'
import { t } from '../../i18n'
import { useSelection, type Period } from './selection'

const RANGES = [1, 3, 5, 10]
const SETTLE_MS = 250
const RELIABLE_AFTER_DAYS = 84

export function HistoryTab({ filter: { days: _days, ...filter } }: { filter: JobQuery }) {
  const s = useSelection()
  const { years, setYears } = s
  const { s_from: _from, s_to: _to, ...selection } = s.query
  const params = { ...filter, ...selection, years }
  const query = useQuery({ queryKey: ['history', params], queryFn: () => api.history(params), placeholderData: keepPreviousData })
  const trends = useQuery({ queryKey: ['trends', params], queryFn: () => api.trends(params), placeholderData: keepPreviousData })
  return (
    <div className="grid grid-cols-1 gap-6">
      <Card title={t('Number of postings')} sub={t('Follows your filters and your selection, except the period. Move the handles to select a span for all tabs.')}
            actions={<div className="flex" role="group" aria-label={t('Time span')}>{RANGES.map(y => (
              <button key={y} aria-pressed={y === years} onClick={() => { s.setPeriod(undefined); setYears(y) }} className={`-ml-px border px-3 py-1.5 font-mono text-xs ${y === years ? 'z-10 border-market-text text-ink' : 'border-line text-muted hover:text-ink'}`}>{plural(y, 'year')}</button>))}</div>}>
        <Loaded query={query}>{h => <Content key={`${h.step}${h.points.length}`} h={h} compare={s.picks.length > 0} />}</Loaded>
      </Card>
      <Loaded query={trends}>{data => <TrendCards t={data} since={query.data?.tracking_since ?? null} />}</Loaded>
    </div>
  )
}

function TrendCards({ t: trends, since }: { t: Trends; since: string | null }) {
  const s = useSelection()
  const label = (iso: string) => trends.step === 'month' ? monthYear(iso) : shortDay(iso), unit = trends.step
  const start = since && new Date(Date.parse(since) + RELIABLE_AFTER_DAYS * 86_400_000)
  const early = start && start > new Date()
  const row = (dim: 'job_types' | 'companies', name: (l: TrendLine) => string) => ({
    dates: trends.dates, dateLabel: label, name, choosing: s.uses(dim), isSelected: (l: TrendLine) => s.has(dim, l.key), onPick: (l: TrendLine) => s.toggle({ dim, value: l.key, label: name(l) }) })
  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      {early && <p className="border-l-2 border-market px-4 py-1 text-sm text-muted lg:col-span-2">{t('Read the comparisons below with care until about {date}. Ads that had closed before daily collection started are missing, so a change can come from that.', { date: day(start.toISOString()) })}</p>}
      <p className="sub lg:col-span-2">{t('These charts also ignore the period. A company or skill from an older week can therefore have no jobs in the period you chose at the top.')}</p>
      <Card title={t('Rising and falling skills')} sub={t('Share of jobs in the last 4 weeks against the 8 weeks before, in percentage points. The shaded part of the curve is the last 4 weeks.')} className="lg:col-span-2" onBlank={() => s.clear('skills', trends.skills.items.map(k => k.id))}><SkillShifts t={trends.skills} /></Card>
      <Card title={t('Job types over time')} sub={unit === 'month' ? t('Share of the jobs posted in each month. Pale bars: fewer than 10 jobs in that month.') : t('Share of the jobs posted in each week. Pale bars: fewer than 10 jobs in that week.')} onBlank={() => s.clear('job_types')}><WeekRows {...row('job_types', l => JOB_TYPES[l.name] ?? l.name)} lines={trends.job_types} shape="share" /></Card>
      <Card title={t('Companies over time')} sub={unit === 'month' ? t('The companies with the most jobs. One square is one month, brighter means more jobs.') : t('The companies with the most jobs. One square is one week, brighter means more jobs.')} onBlank={() => s.clear('companies')}>{trends.companies.length ? <WeekRows {...row('companies', l => l.name)} lines={trends.companies} shape="count" /> : <p className="text-sm text-muted">{t('No company named in these jobs.')}</p>}</Card>
    </div>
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
    : { from: h.points[a].date, to: endOf(h.points[b].date, h.step), label: a === b ? h.step === 'week' ? t('Week of {date}', { date: name(a) }) : name(a) : `${name(a)} – ${name(b)}` }
  useEffect(() => {
    if (!moving) return
    const timer = setTimeout(() => { setPeriod(asPeriod(moving)); setMoving(undefined) }, SETTLE_MS)
    return () => clearTimeout(timer)
  })
  return (
    <>
      <HistoryLine history={h} compare={compare} onPoint={i => setPeriod(from === i && to === i ? undefined : asPeriod([i, i]))} onBlank={() => setPeriod(undefined)} />
      <div className="ml-11 mr-4 mt-2"><SpanSlider values={h.points.map(p => p.jobs)} span={[from, to]} onSpan={setMoving} label={name} /></div>
      <p className="sub mt-3 flex flex-wrap justify-between gap-x-6"><span>{h.tracking_since && t("Daily collection started on {date}. The curve fills up from there, because job boards don't keep old ads.", { date: day(h.tracking_since) })}</span><output className="num">{name(from)} – {name(to)}</output></p>
    </>
  )
}
