import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { useState } from 'react'
import { api, type Job, type Overview } from '../api'
import { DailyLine } from '../charts/DailyLine'
import { RegionMap } from '../charts/RegionMap'
import { Bars, RequiredLegend } from '../components/Bars'
import { ScoreRing } from '../components/ScoreRing'
import { SourceFilters } from '../components/SourceFilters'
import { Card, Loaded, QualificationBadge } from '../components/ui'
import { day, facts, gapText, plural, siteName } from '../format'
import { useChange } from '../navigation'

export function OverviewPage() {
  const query = useQuery({ queryKey: ['overview'], queryFn: api.overview })
  return <Loaded query={query}>{d => <><Hero d={d} /><div className="mx-auto grid max-w-[88rem] gap-5 px-4 md:px-8"><TopJobs /><Market d={d} /></div></>}</Loaded>
}

function Hero({ d }: { d: Overview }) {
  const navigate = useNavigate()
  const { jobs, open, companies, repeated_ads, week, week_before } = d.kpis
  return (
    <section className="relative mx-auto max-w-[100rem] overflow-hidden">
      <div className="pointer-events-none relative z-10 px-4 pt-8 md:absolute md:inset-y-0 md:left-0 md:flex md:w-[42%] md:flex-col md:justify-center md:pl-12 md:pt-0">
        <h1 className="animate-rise"><span className="block font-display text-[7.5rem] leading-[.82] tracking-tight md:text-[13rem]">{jobs}</span>
          <span className="mt-4 block max-w-sm font-display text-2xl leading-snug text-muted md:text-3xl">data, AI and platform jobs posted in Saarland and Luxembourg in the last {d.days} days</span></h1>
        <dl className="mt-7 flex animate-rise flex-wrap gap-x-8 gap-y-4 [animation-delay:150ms]">
          {([['still online', open], ['companies', companies], ['new this week', `${week}`], ['repeated ads removed', repeated_ads]] as const).map(([label, value]) => (
            <div key={label}><dd className="font-display text-3xl text-market-text">{value}</dd><dt className="sub">{label}{label === 'new this week' && `, ${week_before} the week before`}</dt></div>))}
        </dl>
      </div>
      <RegionMap cities={d.cities} onCity={id => void navigate({ to: '/deep-dive', search: { city_id: id } })} />
      <p className="sub px-4 pb-6 md:absolute md:bottom-5 md:right-10 md:p-0 md:text-right">Contour lines show how many jobs are nearby.{d.without_place > 0 && ` ${plural(d.without_place, 'job')} without a town on this map.`}</p>
    </section>
  )
}

function TopJobs() {
  const [filter, setFilter] = useState<{ industries?: string[]; sites?: string[] }>({})
  const query = useQuery({ queryKey: ['recommendations', filter], queryFn: () => api.recommendations(filter), placeholderData: keepPreviousData })
  return (
    <section className="card !overflow-visible">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div><h2 className="font-display text-4xl leading-none">Top 5 to apply to</h2><p className="mt-2 text-sm text-muted">Best match with your profile among the jobs of the last 90 days that are still online</p></div>
        <div className="flex flex-wrap gap-3"><SourceFilters value={filter} onChange={c => setFilter({ ...filter, ...c })} /></div>
      </div>
      <Loaded query={query}>{jobs => jobs.length ? <ol className="mt-5 divide-y divide-line border-t border-line">{jobs.map((j, i) => <JobRow key={j.id} j={j} rank={i + 1} />)}</ol>
        : <p className="py-10 text-center text-sm text-muted">No open job matches this selection. Choose another industry or source.</p>}</Loaded>
    </section>
  )
}

function JobRow({ j, rank }: { j: Job; rank: number }) {
  const change = useChange()
  return (
    <li className="animate-rise" style={{ animationDelay: `${rank * 60}ms` }}>
      <button onClick={() => change({ job: j.id })} className="group -mx-3 flex w-[calc(100%+1.5rem)] items-start gap-4 rounded-xl px-3 py-4 text-left hover:bg-surface-2 md:items-center md:gap-6">
        <span className="hidden w-8 font-display text-4xl text-faint group-hover:text-market-text md:block">{rank}</span>
        <ScoreRing score={j.score} size={56} />
        <span className="min-w-0 flex-1">
          <span className="block font-display text-xl leading-snug group-hover:underline md:text-2xl">{j.title}</span>
          <span className="mt-0.5 block text-sm text-muted">{j.company ?? 'Company not named'}{j.industry && ` · ${j.industry}`} · {facts(j)}</span>
          <span className="mt-1.5 block text-sm">
            {!!j.matched?.length && <span className="text-you-text">{j.matched.length} of {j.matched.length + (j.missing?.length ?? 0)} skills match</span>}
            {!!j.missing?.length && <span className="text-muted"> · missing {j.missing.slice(0, 3).join(', ')}{j.missing.length > 3 && ` and ${j.missing.length - 3} more`}</span>}
            {!!j.gaps?.length && <span className="text-market-text"> · needs {j.gaps.map(gapText).join(', ')}</span>}
          </span>
        </span>
        <span className="hidden shrink-0 flex-col items-end gap-1.5 text-xs text-muted sm:flex"><QualificationBadge value={j.qualification} /><span>{day(j.posted_on)}</span><span>{j.sites.map(siteName).join(', ')}</span></span>
      </button>
    </li>
  )
}

function Market({ d }: { d: Overview }) {
  const navigate = useNavigate()
  const bars = (list: Overview['skills']) => list.map(s => ({ key: s.id, name: s.name, jobs: s.jobs, required: s.required, known: s.known,
    onClick: () => void navigate({ to: '/deep-dive', search: { skill_id: s.id } }) }))
  return (
    <>
      <Card title="Postings per day"><DailyLine daily={d.daily} since={d.kpis.tracking_since} /></Card>
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Main technical skills" sub={`Share of ${plural(d.sample, 'job')} with a description`}><Bars ranks bars={bars(d.skills)} total={d.sample} /><RequiredLegend /></Card>
        <Card title="Platforms in demand" sub="Cloud, data and business platforms"><Bars ranks bars={bars(d.platforms)} total={d.sample} /><RequiredLegend /></Card>
      </div>
      <p className="text-center"><Link to="/deep-dive" className="btn-light px-6 py-2.5">See everything in the deep dive</Link></p>
    </>
  )
}
