import type { DeepDive } from '../../api'
import { IndustryHeatmap } from '../../charts/IndustryHeatmap'
import { Bars } from '../../components/Bars'
import { Card } from '../../components/ui'
import { industryName, plural } from '../../format'

export function MarketTab({ d }: { d: DeepDive }) {
  return (
    <>
      <Card title="Platforms by industry" sub="Share of an industry's jobs that name the platform. The number of jobs is in brackets." className="lg:col-span-4"><IndustryHeatmap d={d} /></Card>
      <Card open title="Salary" sub="Per year, median of the ads that state one" className="lg:col-span-2">
        {d.salary.jobs ? <p className="num text-4xl">€{Math.round(d.salary.low! / 1000)}k<span className="text-muted"> to </span>{Math.round(d.salary.high! / 1000)}k<span className="mt-2 block font-sans text-xs font-normal text-muted">from {plural(d.salary.jobs, 'job')}</span></p>
          : <p className="text-sm text-muted">None of these ads states a salary.</p>}
      </Card>
      <Card title="Who is hiring" sub="Jobs per industry" className="lg:col-span-3"><Bars total={d.total} bars={d.industries.slice(0, 12).map(i => ({ key: i.name, name: industryName(i.name), jobs: i.jobs }))} /></Card>
      <Card title="Typical tasks" className="lg:col-span-3"><Bars total={d.total} bars={d.tasks.map(t => ({ key: t.name, name: t.name, jobs: t.jobs }))} empty="Tasks are recognised with the next run." /></Card>
    </>
  )
}
