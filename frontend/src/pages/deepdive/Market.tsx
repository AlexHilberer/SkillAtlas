import type { DeepDive } from '../../api'
import { IndustryHeatmap } from '../../charts/IndustryHeatmap'
import { ToolBlocks } from '../../charts/ToolBlocks'
import { Card } from '../../components/ui'
import { industryName } from '../../format'
import { t } from '../../i18n'
import { Facet } from './Facet'
import { useSelection } from './selection'

const TASKS = 11

export function MarketTab({ d }: { d: DeepDive }) {
  const s = useSelection()
  return (
    <>
      <Card title={t('Platforms by industry')} sub={t("Share of an industry's jobs that name the platform. Select a cell, a platform or an industry.")} className="lg:col-span-6" onBlank={() => { s.clear('skills', d.skills.filter(k => k.category === 'platform').map(k => k.id)); s.clear('industries') }}><IndustryHeatmap d={d} /></Card>
      <Card title={t('Tools to know')} sub={t('The most requested tools per area. Select a job type to see what it needs.')} className="lg:col-span-6" onBlank={() => { s.clear('skills', d.skills.map(k => k.id)); s.clear('job_types') }}><ToolBlocks d={d} /></Card>
      <Facet dim="industries" chart={d.industries} d={d} name={v => industryName(v.name)} most={10} title={t('Who is hiring')} sub={t('Share of jobs per industry')} className="lg:col-span-4" />
      <Facet dim="tasks" chart={d.tasks} d={d} name={v => v.name} most={TASKS} title={t('Typical tasks')} sub={t('Share of jobs that describe the task')} className="lg:col-span-2" empty={t('No tasks recognised in these jobs.')} />
    </>
  )
}
