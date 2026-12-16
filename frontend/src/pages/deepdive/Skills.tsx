import { useQuery } from '@tanstack/react-query'
import { api, type DeepDive, type JobQuery } from '../../api'
import { SkillNetwork } from '../../charts/SkillNetwork'
import { SkillTreemap } from '../../charts/SkillTreemap'
import { SkillTrend } from '../../charts/SkillTrend'
import { KnownLegend } from '../../components/Bars'
import { Card, Loaded } from '../../components/ui'
import { useChange } from '../../navigation'

export function SkillsTab({ d, filter }: { d: DeepDive; filter: JobQuery }) {
  const change = useChange()
  const onSkill = (id: number) => change({ skills: [id] })
  const skill = [...d.skills, ...d.general].find(s => s.id === filter.skills?.[0]) ?? d.skills[0]
  return (
    <>
      <Card title="How skills connect" sub="Linked skills appear in the same ads. Select one to see only its jobs." actions={<KnownLegend />} className="lg:col-span-4"><SkillNetwork d={d} onSkill={onSkill} /></Card>
      {skill && <Card open title={`${skill.name} over time`} sub="Share of all jobs per week, without filters" className="lg:col-span-2"><Trend id={skill.id} /></Card>}
      <Card title="The skill landscape" sub="Technical skills named in at least 3 jobs, sized by the number of jobs" actions={<KnownLegend />} className="lg:col-span-6"><SkillTreemap d={d} onSkill={onSkill} /></Card>
    </>
  )
}

function Trend({ id }: { id: number }) {
  const query = useQuery({ queryKey: ['trend', id], queryFn: () => api.trend(id) })
  return <Loaded query={query}>{t => <SkillTrend trend={t} />}</Loaded>
}
