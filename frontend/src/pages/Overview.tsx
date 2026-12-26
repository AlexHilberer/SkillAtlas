import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useNavigate, useSearch } from '@tanstack/react-router'
import { useEffect, useMemo, useState } from 'react'
import { api, type Job, type JobQuery, type Overview } from '../api'
import { DailyLine } from '../charts/DailyLine'
import { Intro } from '../charts/Intro'
import { MapTimeline } from '../charts/MapTimeline'
import { RegionMap } from '../charts/RegionMap'
import type { Span } from '../charts/SpanSlider'
import { reducedMotion } from '../charts/theme'
import { Bars, RequiredLegend } from '../components/Bars'
import { Score } from '../components/Score'
import { Card, Loaded, QualificationBadge } from '../components/ui'
import { ago, dateTime, day, facts, levelNote, match, plural, shortDay, siteName } from '../format'
import { t } from '../i18n'
import { onlyFilters, useChange } from '../navigation'
import { useSelection } from './deepdive/selection'

const SEEN = 'skillatlas.intro'

export function OverviewPage() {
  const search = useSearch({ from: '__root__' }), filter = onlyFilters(search)
  const [intro, setIntro] = useState(() => !search.job && !search.settings && !sessionStorage.getItem(SEEN) && !reducedMotion())
  const [live, setLive] = useState(!intro)
  const query = useQuery({ queryKey: ['overview', filter], queryFn: () => api.overview(filter), placeholderData: keepPreviousData })
  const failed = query.isError
  useEffect(() => { if (failed) { setIntro(false); setLive(true) } }, [failed])
  return (
    <>
      {intro && <Intro onLand={() => setLive(true)} onDone={() => { sessionStorage.setItem(SEEN, '1'); setIntro(false) }} />}
      <Loaded query={query}>{d => (
        <>
          <Hero key={d.days} d={d} live={live} onIntro={() => { setLive(false); setIntro(true) }} />
          <div className="mx-auto grid max-w-[92rem] gap-10 px-4 md:px-8"><TopJobs filter={filter} days={d.days} /><Market d={d} /></div>
        </>)}</Loaded>
    </>)
}

function Hero({ d, live, onIntro }: { d: Overview; live: boolean; onIntro: () => void }) {
  const navigate = useNavigate()
  const { toggle } = useSelection()
  const { jobs, companies, repeated_ads, week, week_before, updated_at } = d.kpis
  const last = d.daily.length - 1
  const [[from, to], setSpan] = useState<Span>([0, last])
  const everything = from === 0 && to === last
  const until = useMemo(() => { let sum = 0; return d.daily.map(x => sum += x.jobs) }, [d.daily])
  const shown = everything ? jobs : until[to] - (until[from - 1] ?? 0)
  const count = useCount(live ? shown : 0)
  const facts: [string, number][] = [[t('ads read'), jobs + repeated_ads], [t('companies'), companies], [t('new this week, {n} the week before', { n: week_before }), week], [t('repeated ads removed'), repeated_ads]]
  const when = everything ? d.days === 3650 ? t('in the last 10 years') : t('in the last {n} days', { n: d.days })
    : to === last ? t('since {date}', { date: day(d.daily[from].date) }) : t('from {from} to {to}', { from: shortDay(d.daily[from].date), to: day(d.daily[to].date) })
  return (
    <section className="relative overflow-hidden">
      <div className="pointer-events-none relative z-10 px-4 pt-8 md:absolute md:inset-x-0 md:top-0 md:mx-auto md:flex md:h-[clamp(36rem,54vw,52rem)] md:max-w-[92rem] md:flex-col md:justify-center md:px-8 md:pt-0 [&>*]:md:max-w-[34%]">
        <h1><span className="num block text-[6.5rem] leading-[.85] !tracking-[-.07em] md:text-[clamp(8rem,13vw,13rem)]" aria-label={String(shown)}>{count}</span>
          <span className="mt-5 block max-w-sm text-lg leading-snug text-muted md:text-xl">{t('data, AI and platform jobs posted in Saarland, Luxembourg and the Trier region {when}', { when })}</span></h1>
        {live && <dl className="mt-8 grid max-w-md animate-rise grid-cols-2 gap-x-8 gap-y-5 [animation-delay:500ms]">
          {facts.map(([label, value]) => <div key={label} className="border-l border-market pl-3"><dd className="num text-2xl">{value}</dd><dt className="sub">{label}</dt></div>)}
        </dl>}
      </div>
      <RegionMap cities={d.cities} ages={[last - to, last - from]} live={live} onCity={id => { toggle({ dim: 'cities', value: id, label: d.cities.find(c => c.id === id)!.name }); void navigate({ to: '/deep-dive', search: onlyFilters }) }} />
      <div className="mx-auto max-w-[92rem] px-4 pb-6 md:px-8">
        <MapTimeline daily={d.daily} span={[from, to]} onSpan={setSpan} onIntro={onIntro} />
        <p className="sub mt-3 flex flex-wrap justify-between gap-x-6"><span>{t('Contour lines show how many jobs are nearby. Pulsing towns have new jobs this week.')}{d.without_place > 0 && ` ${t('{jobs} without a town on this map.', { jobs: plural(d.without_place, 'job') })}`}</span>
          {updated_at && <span>{t('Last updated {time}', { time: dateTime(updated_at) })}</span>}</p>
      </div>
    </section>
  )
}

/** A whole number that runs to its new value. */
function useCount(target: number) {
  const [shown, setShown] = useState(target)
  useEffect(() => {
    if (shown === target) return
    if (reducedMotion()) { setShown(target); return }
    const frame = requestAnimationFrame(() => setShown(shown + Math.sign(target - shown) * Math.max(1, Math.round(Math.abs(target - shown) * .09))))
    return () => cancelAnimationFrame(frame)
  }, [shown, target])
  return shown
}

function TopJobs({ filter, days }: { filter: JobQuery; days: number }) {
  const query = useQuery({ queryKey: ['recommendations', filter], queryFn: () => api.recommendations(filter), placeholderData: keepPreviousData })
  return (
    <Card open title={t('Top 5 to apply to')} sub={t('Highest scores among the jobs of the last {days} days you qualify or nearly qualify for, weighted by your levels and focus skills', { days })}>
      <Loaded query={query}>{jobs => jobs.length ? <ol className="divide-y divide-line">{jobs.map((j, i) => <JobRow key={j.id} j={j} rank={i + 1} />)}</ol>
        : <p className="py-10 text-center text-sm text-muted">{t('No job matches your filters. Remove one or choose a longer period.')}</p>}</Loaded>
    </Card>
  )
}

function JobRow({ j, rank }: { j: Job; rank: number }) {
  const change = useChange()
  const { have, missing } = match(j)
  return (
    <li className="animate-rise" style={{ animationDelay: `${rank * 60}ms` }}>
      <button onClick={() => change({ job: j.id })} className="group -mx-3 flex w-[calc(100%+1.5rem)] items-start gap-5 px-3 py-6 text-left hover:bg-surface md:items-center md:gap-7">
        <Score score={j.score} />
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1"><span className="text-lg font-medium leading-snug group-hover:underline md:text-xl">{j.title}</span>
            {j.qualification !== 'qualified' && <QualificationBadge value={j.qualification} />}{levelNote(j) && <span className="chip text-market-text">{levelNote(j)}</span>}</span>
          <span className="mt-1 block text-sm text-muted">{j.company ?? t('Company not named')} · {facts(j)}</span>
          <span className="mt-2 block text-sm leading-relaxed"><span className="text-you-text">{have}</span> <span className="text-muted">{missing}</span></span>
          <span className="mt-1 block text-xs text-muted md:hidden">{ago(j.posted_on)}</span>
        </span>
        <span className="hidden shrink-0 text-right text-sm text-muted md:block">{ago(j.posted_on)}<span className="mt-1 block text-xs text-faint">{j.sites.map(siteName).join(', ')}</span></span>
      </button>
    </li>
  )
}

function Market({ d }: { d: Overview }) {
  const navigate = useNavigate()
  const { toggle } = useSelection()
  const bars = (list: Overview['skills']) => list.map(s => ({ key: s.id, name: s.name, jobs: s.jobs, required: s.required, known: s.known,
    onClick: () => { toggle({ dim: 'skills', value: s.id, label: s.name }); void navigate({ to: '/deep-dive', search: onlyFilters }) } }))
  return (
    <>
      <Card title={t('Postings per day')}><DailyLine daily={d.daily} since={d.kpis.tracking_since} /></Card>
      <div className="grid gap-10 lg:grid-cols-2">
        <Card open title={t('Main technical skills')} sub={t('Share of {jobs} with a description', { jobs: plural(d.sample, 'job') })}><Bars ranks bars={bars(d.skills)} total={d.sample} /><RequiredLegend /></Card>
        <Card open title={t('Main tools')} sub={t('Products and libraries')}><Bars ranks bars={bars(d.tools)} total={d.sample} /><RequiredLegend /></Card>
        <Card open title={t('Main methods')} sub={t('Practices and disciplines')}><Bars ranks bars={bars(d.methods)} total={d.sample} /><RequiredLegend /></Card>
        <Card open title={t('Platforms in demand')} sub={t('Cloud, data and business platforms')}><Bars ranks bars={bars(d.platforms)} total={d.sample} /><RequiredLegend /></Card>
      </div>
      <p className="text-center"><Link to="/deep-dive" search={onlyFilters} className="btn-light">{t('Continue in the deep dive')}</Link></p>
    </>
  )
}
