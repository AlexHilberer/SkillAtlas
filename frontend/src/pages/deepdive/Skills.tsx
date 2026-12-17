import type { DeepDive } from '../../api'
import { LevelGap } from '../../charts/LevelGap'
import { SkillNetwork } from '../../charts/SkillNetwork'
import { SkillPairs } from '../../charts/SkillPairs'
import { KnownLegend } from '../../components/Bars'
import { Card } from '../../components/ui'
import { t } from '../../i18n'
import { useSelection } from './selection'

export function SkillsTab({ d }: { d: DeepDive }) {
  const s = useSelection()
  const clear = () => s.clear('skills', d.skills.map(k => k.id))
  const chosen = s.picks.filter(p => p.dim === 'skills').map(p => p.label)
  const { total, junior, senior } = d.level_gap
  return (
    <>
      <Card title={t('Junior against senior')} sub={t('For each skill: the share of junior jobs (intern, junior) and of senior jobs (senior, lead) that name it. Hollow dot junior, filled dot senior. {stated} of {total} jobs state one of these levels.', { stated: junior + senior, total })} className="lg:col-span-6" onBlank={clear}><LevelGap gap={d.level_gap} /></Card>
      <Card title={chosen.length ? t('What goes with {skills}', { skills: chosen.join(t(' and ')) }) : t('What goes together')} sub={t('Skills that come together far more often than in all jobs. The white mark is the share of all jobs.')} className="lg:col-span-3" onBlank={clear}><SkillPairs d={d} /></Card>
      <Card title={t('How skills connect')} sub={t('Linked skills appear in the same ads. Size shows the demand.')} actions={<KnownLegend />} className="lg:col-span-3" onBlank={clear}><SkillNetwork d={d} /></Card>
    </>
  )
}
