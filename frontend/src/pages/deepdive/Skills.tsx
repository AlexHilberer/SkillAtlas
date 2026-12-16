import { useQuery } from '@tanstack/react-query'
import { api, type DeepDive } from '../../api'
import { SkillLanes } from '../../charts/SkillLanes'
import { SkillNetwork } from '../../charts/SkillNetwork'
import { SkillTrend } from '../../charts/SkillTrend'
import { KnownLegend } from '../../components/Bars'
import { Card, Loaded } from '../../components/ui'
import { useSelection } from './selection'

export function SkillsTab({ d }: { d: DeepDive }) {
  const s = useSelection()
  const clear = () => s.clear('skills', d.skills.map(k => k.id))
  const last = s.picks.findLast(p => p.dim === 'skills')
  const skill = last ? { id: Number(last.value), name: last.label } : d.skills[0]
  return (
    <>
      <Card title="How skills connect" sub="Linked skills appear in the same ads. Select several to see the jobs that name all of them." actions={<KnownLegend />} className="lg:col-span-4" onBlank={clear}><SkillNetwork d={d} /></Card>
      {skill && <Card open title={`${skill.name} over time`} sub="Share of all jobs per week, without filters" className="lg:col-span-2"><Trend id={skill.id} /></Card>}
      <Card title="Demand by category" sub="Every technical skill that at least 3 jobs name" actions={<KnownLegend />} className="lg:col-span-6" onBlank={clear}><SkillLanes d={d} /></Card>
    </>
  )
}

function Trend({ id }: { id: number }) {
  const query = useQuery({ queryKey: ['trend', id], queryFn: () => api.trend(id) })
  return <Loaded query={query}>{t => <SkillTrend trend={t} />}</Loaded>
}
