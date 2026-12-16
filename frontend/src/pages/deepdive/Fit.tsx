import type { DeepDive } from '../../api'
import { Bars, RequiredLegend } from '../../components/Bars'
import { Card } from '../../components/ui'
import { plural, QUALIFICATION } from '../../format'
import { useChange } from '../../navigation'

const ORDER = ['qualified', 'stretch', 'not_yet', 'unclear'] as const
const COLOUR = { qualified: 'bg-you', stretch: 'bg-market', not_yet: 'bg-[#4d5764]', unclear: 'bg-line' }

export function FitTab({ d }: { d: DeepDive }) {
  const change = useChange()
  const onSkill = (id: number) => change({ skills: [id] })
  const jobs = (name: typeof ORDER[number]) => d.qualification.find(q => q.name === name)?.jobs ?? 0
  return (
    <>
      <Card open title="Your position" sub={`Among these ${plural(d.total, 'job')}`} className="lg:col-span-6">
        <div className="flex h-5 gap-0.5" aria-hidden>{ORDER.map(k => jobs(k) > 0 && <span key={k} className={`origin-left animate-grow ${COLOUR[k]}`} style={{ flex: jobs(k) }} />)}</div>
        <dl className="mt-5 grid grid-cols-2 gap-6 md:grid-cols-4">{ORDER.map(k => (
          <div key={k}><dd className="num text-4xl">{jobs(k)}</dd><dt className="mt-1 text-sm"><i className={`mr-2 inline-block size-2.5 ${COLOUR[k]}`} />{QUALIFICATION[k].label}</dt><p className="sub mt-1 max-w-60">{QUALIFICATION[k].hint}</p></div>))}</dl>
      </Card>
      <Card title="What to learn next" sub="Required skills you don't have. Jobs unlocked means: with this one skill you would qualify." className="lg:col-span-3">
        {d.gaps.length ? <table className="tbl"><thead><tr><th>Skill</th><th className="!text-right">Required in</th><th className="!text-right">Jobs unlocked</th></tr></thead>
          <tbody>{d.gaps.map(g => <tr key={g.id}><td><button className="text-left hover:underline" onClick={() => onSkill(g.id)}>{g.name}</button></td><td className="num text-right text-muted">{g.required}</td>
            <td className={`num text-right ${g.unlocks ? 'text-you-text' : 'text-faint'}`}>{g.unlocks ? `+${g.unlocks}` : '0'}</td></tr>)}</tbody></table> : <p className="text-sm text-muted">You have every required skill in these jobs.</p>}
      </Card>
      <Card title="General skills" sub="What is expected beyond technology" className="lg:col-span-3"><Bars total={d.total} bars={d.general.map(s => ({ key: s.id, name: s.name, jobs: s.jobs, required: s.required, known: s.known, onClick: () => onSkill(s.id) }))} /><RequiredLegend /></Card>
    </>
  )
}
