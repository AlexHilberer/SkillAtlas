import type { DeepDive } from '../../api'
import { LevelGap } from '../../charts/LevelGap'
import { SkillNetwork } from '../../charts/SkillNetwork'
import { SkillPairs } from '../../charts/SkillPairs'
import { KnownLegend } from '../../components/Bars'
import { Card } from '../../components/ui'
import { useSelection } from './selection'

export function SkillsTab({ d }: { d: DeepDive }) {
  const s = useSelection()
  const clear = () => s.clear('skills', d.skills.map(k => k.id))
  const chosen = s.picks.filter(p => p.dim === 'skills').map(p => p.label)
  const { total, junior, senior } = d.level_gap
  return (
    <>
      <Card title="Junior against senior" sub={`Share of junior and of senior jobs that name a skill, whichever skills you select. ${junior + senior} of ${total} jobs state one of these levels.`} className="lg:col-span-6" onBlank={() => { clear(); s.clear('levels') }}><LevelGap gap={d.level_gap} /></Card>
      <Card title={chosen.length ? `What goes with ${chosen.join(' and ')}` : 'What goes together'} sub="Skills that come together far more often than in all jobs. The white mark is the share of all jobs." className="lg:col-span-3" onBlank={clear}><SkillPairs d={d} /></Card>
      <Card title="How skills connect" sub="Linked skills appear in the same ads. Size shows the demand." actions={<KnownLegend />} className="lg:col-span-3" onBlank={clear}><SkillNetwork d={d} /></Card>
    </>
  )
}
