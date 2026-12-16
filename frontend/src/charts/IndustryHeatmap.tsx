import { useMemo } from 'react'
import type { DeepDive } from '../api'
import { industryName, percent } from '../format'
import { useMedia } from '../useMedia'
import { EChart } from './EChart'
import { axis, C, tip, tooltip } from './theme'

const ROWS = 9, COLUMNS = 8, COLUMNS_PHONE = 4

/** Share of an industry's jobs that name a platform. Industries with few jobs are marked on the axis. */
export function IndustryHeatmap({ d }: { d: DeepDive }) {
  const wide = useMedia('(min-width: 768px)')
  const option = useMemo(() => {
    const platforms = d.skills.filter(s => s.category === 'platform').slice(0, ROWS).map(s => s.name).reverse()
    const industries = d.industries.filter(i => i.name !== 'none').slice(0, wide ? COLUMNS : COLUMNS_PHONE)
    const count = new Map(d.platform_industry.map(p => [`${p.platform}|${p.industry}`, p.jobs]))
    const cells = industries.flatMap((ind, x) => platforms.map((p, y) => ({ value: [x, y, Math.round(100 * (count.get(`${p}|${ind.name}`) ?? 0) / ind.jobs)],
      jobs: count.get(`${p}|${ind.name}`) ?? 0, platform: p, industry: ind })))
    return {
      grid: { left: 132, right: 10, top: 8, bottom: 96 },
      tooltip: { ...tooltip, formatter: (p: { data: typeof cells[number] }) => tip(`${p.data.platform} in ${p.data.industry.name}`, `${p.data.jobs} of ${p.data.industry.jobs} jobs (${percent(p.data.jobs, p.data.industry.jobs)})`) },
      xAxis: { type: 'category', data: industries.map(i => `${industryName(i.name)} (${i.jobs})`), ...axis, splitLine: { show: false }, axisLine: { show: false },
               axisLabel: { ...axis.axisLabel, rotate: 32, width: 120, overflow: 'truncate', interval: 0 } },
      yAxis: { type: 'category', data: platforms, ...axis, splitLine: { show: false }, axisLine: { show: false }, axisLabel: { ...axis.axisLabel, width: 122, overflow: 'truncate' } },
      visualMap: { show: false, min: 0, max: 60, inRange: { color: ['#15191e', '#463214', '#a2681a', '#ffb84d'] } },
      series: [{ type: 'heatmap', data: cells, itemStyle: { borderColor: C.surface, borderWidth: 3 },
                 label: { show: true, fontSize: 11, formatter: (p: { data: typeof cells[number] }) => p.data.jobs ? `${p.data.value[2]}%` : '', color: '#fff', textBorderColor: '#0007', textBorderWidth: 2 },
                 emphasis: { itemStyle: { borderColor: C.ink, borderWidth: 1 } } }],
    }
  }, [d, wide])
  return <EChart option={option} className="h-96" label="Share of jobs per industry that name a platform" />
}
