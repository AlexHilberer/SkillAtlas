import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useNavigate, useSearch } from '@tanstack/react-router'
import { useState } from 'react'
import { api, type Demand, type JobQuery, type SkillDemand } from '../api'
import { Bars, RequiredLegend } from '../components/Bars'
import { FilterBar } from '../components/FilterBar'
import { Icon } from '../components/Icon'
import { TrendLine } from '../components/TrendLine'
import { Card, Empty, Loaded, Page } from '../components/ui'
import { EDUCATION, LANGUAGES, percent, plural, SENIORITY, WORKING } from '../format'

export function Roles() {
  const search = useSearch({ from: '/roles' })
  const navigate = useNavigate({ from: '/roles' })
  const filters = useQuery({ queryKey: ['filters'], queryFn: api.filters }).data
  const query = useQuery({ queryKey: ['demand', search], queryFn: () => api.demand(search), placeholderData: keepPreviousData })
  const role = filters?.roles.find(r => r.id === search.role_id)?.name
  return (
    <Page title={role ?? 'What roles require'} sub={query.data && `Based on ${plural(query.data.total, 'job')}`}
          actions={<Link to="/jobs" search={search} className="btn-light">Show these jobs</Link>}>
      <FilterBar value={search} onChange={c => void navigate({ search: s => ({ ...s, ...c }) })} />
      <Loaded query={query}>{d => d.total ? <Content d={d} search={search} /> : <div className="card"><Empty>No jobs match these filters. Try a longer period or another place.</Empty></div>}</Loaded>
    </Page>
  )
}

function Content({ d, search }: { d: Demand; search: JobQuery }) {
  const [selected, setSelected] = useState<number>()
  const hard = d.skills.filter(s => s.kind !== 'soft'), soft = d.skills.filter(s => s.kind === 'soft')
  const current = d.skills.find(s => s.id === selected)
  const simple = (names: Record<string, string>, values: { name: string | null; jobs: number }[]) =>
    values.map(v => ({ key: v.name ?? 'none', name: v.name ? names[v.name] ?? v.name : <span className="text-muted">Not stated</span>, jobs: v.jobs }))
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Technical skills" sub={<>Share of jobs that name the skill. <Icon name="check" className="inline size-3 text-good" /> marks skills in your profile.</>} className="lg:row-span-2">
        <RequiredLegend /><SkillBars skills={hard} total={d.total} selected={selected} onSelect={setSelected} initial={20} />
      </Card>
      <Card title="General skills"><SkillBars skills={soft} total={d.total} selected={selected} onSelect={setSelected} initial={8} /></Card>
      <Card title="Languages" sub="Required, accepted as one of several, or optional">
        {d.languages.length ? <div className="overflow-x-auto"><table className="tbl"><thead><tr><th>Language</th><th>Required</th><th>One of several</th><th>Optional</th><th>Usual level</th></tr></thead>
          <tbody>{d.languages.map(l => (
            <tr key={l.language}><td>{LANGUAGES[l.language] ?? l.language}</td><td title={plural(l.required, 'job')}>{percent(l.required, d.total)}</td>
              <td title={plural(l.alternative, 'job')}>{percent(l.alternative, d.total)}</td><td title={plural(l.preferred, 'job')}>{percent(l.preferred, d.total)}</td><td>{l.usual_level ?? '–'}</td></tr>))}
          </tbody></table></div> : <Empty>No posting names a language.</Empty>}
      </Card>
      {current && <Card title={`${current.name} over time`} className="lg:col-span-2"><SkillTrend id={current.id} role={search.role_id} />
        <Link to="/jobs" search={{ ...search, skill_id: current.id }} className="link mt-2 inline-block text-sm">Show the {plural(current.jobs, 'job')}</Link></Card>}
      <Card title="Typical tasks" sub="Share of jobs with at least one such task"><Bars total={d.total} bars={d.responsibilities.map(r => ({ key: r.name, name: r.name, jobs: r.jobs }))} /></Card>
      <Card title="Often asked for together">
        {d.pairs.length ? <table className="tbl"><tbody>{d.pairs.map(p => <tr key={p.a + p.b}><td>{p.a} + {p.b}</td><td className="text-right text-muted">{plural(p.jobs, 'job')}</td></tr>)}</tbody></table>
          : <Empty>No two skills appear together in three or more jobs.</Empty>}
      </Card>
      <Card title="Level and experience" sub={d.experience.median !== null ? `Median minimum experience: ${d.experience.median} years (stated in ${plural(d.experience.jobs, 'job')})` : 'No posting states years of experience'}>
        <Bars total={d.total} bars={simple(SENIORITY, d.seniority)} />
      </Card>
      <Card title="Lowest accepted degree"><Bars total={d.total} bars={simple(EDUCATION, d.education)} /></Card>
      <Card title="Where the work happens"><Bars total={d.total} bars={simple(WORKING, d.working_model)} /></Card>
      <Card title="Salary" sub="Yearly, only from postings that state it">
        {d.salary.jobs ? <p className="text-2xl font-semibold">€{Math.round(d.salary.low! / 1000)}k–{Math.round(d.salary.high! / 1000)}k<span className="ml-2 text-sm font-normal text-muted">median of {plural(d.salary.jobs, 'job')}</span></p>
          : <p className="text-sm text-muted">None of these postings states a salary.</p>}
      </Card>
    </div>
  )
}

function SkillBars({ skills, total, selected, onSelect, initial }: { skills: SkillDemand[]; total: number; selected?: number; onSelect: (id: number | undefined) => void; initial: number }) {
  const [all, setAll] = useState(false)
  if (!skills.length) return <Empty>None found in these jobs.</Empty>
  return (
    <div className="mt-2">
      <Bars total={total} bars={(all ? skills : skills.slice(0, initial)).map(s => ({
        key: s.id, jobs: s.jobs, required: s.required, active: s.id === selected, onClick: () => onSelect(s.id === selected ? undefined : s.id),
        name: <span className="inline-flex max-w-full items-center gap-1"><span className="truncate">{s.name}</span>{s.known && <Icon name="check" className="size-3.5 text-good" />}</span>,
        detail: `${s.name}: ${s.jobs} of ${total} jobs, required in ${s.required}, optional in ${s.preferred}${s.known ? ', in your profile' : ''}` }))} />
      {skills.length > initial && <button className="link mt-2 px-2 text-sm" onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show all ${skills.length}`}</button>}
    </div>
  )
}

function SkillTrend({ id, role }: { id: number; role?: number }) {
  const query = useQuery({ queryKey: ['trend', id, role], queryFn: () => api.trend(id, role) })
  return <Loaded query={query}>{t => <TrendLine trend={t} />}</Loaded>
}
