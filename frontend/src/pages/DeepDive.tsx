import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useSearch } from '@tanstack/react-router'
import { api, type DeepDive, type JobQuery } from '../api'
import { IndustryHeatmap } from '../charts/IndustryHeatmap'
import { SkillNetwork } from '../charts/SkillNetwork'
import { SkillTreemap } from '../charts/SkillTreemap'
import { SkillTrend } from '../charts/SkillTrend'
import { Bars, KnownLegend, RequiredLegend } from '../components/Bars'
import { FilterBar } from '../components/FilterBar'
import { JobTable } from '../components/JobTable'
import { PipelineCard } from '../components/PipelineCard'
import { Card, Loaded } from '../components/ui'
import { EDUCATION, LANGUAGES, percent, plural, QUALIFICATION, SENIORITY, WORKING } from '../format'
import { useChange } from '../navigation'

export function DeepDivePage() {
  const { job: _job, settings: _settings, ...filter } = useSearch({ from: '__root__' })
  const change = useChange()
  const query = useQuery({ queryKey: ['deepdive', filter], queryFn: () => api.deepdive(filter), placeholderData: keepPreviousData })
  return (
    <div className="mx-auto grid max-w-[88rem] gap-5 px-4 pt-8 md:px-8">
      <header><h1 className="font-display text-5xl leading-none md:text-7xl">Deep dive</h1>
        <p className="mt-3 text-muted">{query.data ? `${plural(query.data.total, 'job')} with a description match your filters` : 'Loading'}{query.data && query.data.total > 0 && query.data.total < 20 && '. This is a small sample, so read shares with care'}.</p></header>
      <div className="card !p-4"><FilterBar value={filter} onChange={change} /></div>
      <Loaded query={query}>{d => d.total ? <Content d={d} filter={filter} onSkill={id => change({ skill_id: id })} />
        : <div className="card py-12 text-center text-sm text-muted">No job matches these filters. Choose a longer period or reset the filters.</div>}</Loaded>
      <PipelineCard />
      <JobTable key={JSON.stringify(filter)} filter={filter} />
    </div>
  )
}

function Content({ d, filter, onSkill }: { d: DeepDive; filter: JobQuery; onSkill: (id: number) => void }) {
  const trendSkill = d.skills.find(s => s.id === filter.skill_id) ?? d.general.find(s => s.id === filter.skill_id) ?? d.skills[0]
  const named = (names: Record<string, string>, values: { name: string | null; jobs: number }[]) => values.map(v => ({ key: v.name ?? '-', name: v.name ? names[v.name] ?? v.name : 'Not stated', jobs: v.jobs }))
  const fit = (name: keyof typeof QUALIFICATION) => d.qualification.find(q => q.name === name)?.jobs ?? 0
  const years = d.years.filter(y => y.name !== null).sort((a, b) => a.name! - b.name!)
  return (
    <div className="grid gap-5 lg:grid-cols-6">
      <Card title="How skills connect" sub="Linked skills appear in the same ads. Select one to see only its jobs." actions={<KnownLegend />} className="lg:col-span-4"><SkillNetwork d={d} onSkill={onSkill} /></Card>
      <div className="grid min-w-0 content-start gap-5 lg:col-span-2">
        <Card title="Your position" sub={`Among these ${plural(d.total, 'job')}`}>
          <dl className="grid grid-cols-2 gap-4">{(['qualified', 'stretch', 'not_yet', 'unclear'] as const).map(k => (
            <div key={k} title={QUALIFICATION[k].hint}><dd className={`font-display text-4xl ${k === 'qualified' ? 'text-you-text' : k === 'stretch' ? 'text-market-text' : 'text-muted'}`}>{fit(k)}</dd><dt className="sub">{QUALIFICATION[k].label}</dt></div>))}</dl>
        </Card>
        {trendSkill && <Card title={`${trendSkill.name} over time`} sub="Share of all jobs per week, without filters"><Trend id={trendSkill.id} /></Card>}
      </div>
      <Card title="The skill landscape" sub="Technical skills named in at least 3 jobs, sized by the number of jobs" actions={<KnownLegend />} className="lg:col-span-6"><SkillTreemap d={d} onSkill={onSkill} /></Card>
      <Card title="What to learn next" sub="Required skills you don't have. Jobs unlocked means: with this one skill you would qualify." className="lg:col-span-3">
        {d.gaps.length ? <table className="tbl"><thead><tr><th>Skill</th><th className="!text-right">Required in</th><th className="!text-right">Jobs unlocked</th></tr></thead>
          <tbody>{d.gaps.map(g => <tr key={g.id}><td><button className="hover:underline" onClick={() => onSkill(g.id)}>{g.name}</button></td><td className="text-right text-muted">{plural(g.required, 'job')}</td>
            <td className={`text-right font-medium ${g.unlocks ? 'text-you-text' : 'text-faint'}`}>{g.unlocks ? `+${g.unlocks}` : '0'}</td></tr>)}</tbody></table> : <p className="text-sm text-muted">You have every required skill in these jobs.</p>}
      </Card>
      <Card title="Platforms by industry" sub="Share of an industry's jobs that name the platform. The number of jobs is in brackets." className="lg:col-span-3"><IndustryHeatmap d={d} /></Card>
      <Card title="General skills" className="lg:col-span-3"><Bars total={d.total} bars={d.general.map(s => ({ key: s.id, name: s.name, jobs: s.jobs, required: s.required, known: s.known, onClick: () => onSkill(s.id) }))} /><RequiredLegend /></Card>
      <Card title="Typical tasks" className="lg:col-span-3"><Bars total={d.total} bars={d.tasks.map(t => ({ key: t.name, name: t.name, jobs: t.jobs }))} empty="Tasks are recognised with the next run." /></Card>
      <Card title="Languages" className="lg:col-span-4">
        {d.languages.length ? <div className="overflow-x-auto"><table className="tbl"><thead><tr><th>Language</th><th>Required</th><th>One of several</th><th>Optional</th><th>Usual level</th></tr></thead>
          <tbody>{d.languages.map(l => <tr key={l.language}><td>{LANGUAGES[l.language] ?? l.language}</td>{[l.required, l.alternative, l.preferred].map((n, i) => <td key={i} title={plural(n, 'job')}>{n ? percent(n, d.total) : '–'}</td>)}<td>{l.usual_level ?? '–'}</td></tr>)}</tbody></table></div>
          : <p className="text-sm text-muted">No ad names a language.</p>}
      </Card>
      <Card title="Salary" sub="Per year, median of the ads that state one" className="lg:col-span-2">
        {d.salary.jobs ? <p className="font-display text-5xl">€{Math.round(d.salary.low! / 1000)}k<span className="text-muted"> to </span>{Math.round(d.salary.high! / 1000)}k<span className="mt-2 block font-sans text-xs text-muted">from {plural(d.salary.jobs, 'job')}</span></p>
          : <p className="text-sm text-muted">None of these ads states a salary.</p>}
      </Card>
      <Card title="Level" className="lg:col-span-2"><Bars total={d.total} bars={named(SENIORITY, d.seniority)} /></Card>
      <Card title="Minimum experience" sub={years.length ? `Stated in ${plural(years.reduce((n, y) => n + y.jobs, 0), 'job')}` : undefined} className="lg:col-span-2"><Bars total={d.total} bars={years.map(y => ({ key: y.name!, name: `${y.name}+ years`, jobs: y.jobs }))} empty="No ad states years of experience." /></Card>
      <div className="grid min-w-0 content-start gap-5 lg:col-span-2">
        <Card title="Where the work happens"><Bars total={d.total} bars={named(WORKING, d.working_model)} /></Card>
        <Card title="Lowest accepted degree"><Bars total={d.total} bars={named(EDUCATION, d.education)} /></Card>
      </div>
    </div>
  )
}

function Trend({ id }: { id: number }) {
  const query = useQuery({ queryKey: ['trend', id], queryFn: () => api.trend(id) })
  return <Loaded query={query}>{t => <SkillTrend trend={t} />}</Loaded>
}
