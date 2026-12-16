import { useMemo } from 'react'
import type { Trend } from '../api'
import { day, percent, shortDay } from '../format'
import { EChart } from './EChart'
import { axis, C, tip, tooltip } from './theme'

/** Weekly share of jobs that name the skill. The dashed part comes from term statistics before the skill was learned. */
export function SkillTrend({ trend }: { trend: Trend }) {
  const option = useMemo(() => {
    const weeks = trend.weeks, share = weeks.map(w => Math.round(100 * w.jobs / w.total))
    const exact = weeks.findIndex(w => !w.approximate), from = exact < 0 ? weeks.length : exact
    const line = { type: 'line', symbol: 'circle', symbolSize: 7, itemStyle: { color: C.marketText, borderColor: C.surface, borderWidth: 2 }, smooth: .25 }
    return {
      grid: { left: 40, right: 16, top: 16, bottom: 28 },
      tooltip: { ...tooltip, trigger: 'axis', formatter: (p: { dataIndex: number }[]) => {
        const w = weeks[p[0].dataIndex]
        return tip(`Week of ${day(w.week)}`, `${w.jobs} of ${w.total} jobs (${percent(w.jobs, w.total)})`, ...(w.approximate ? ['approximate'] : [])) } },
      xAxis: { type: 'category', data: weeks.map(w => w.week), ...axis, splitLine: { show: false }, axisLabel: { ...axis.axisLabel, formatter: shortDay, hideOverlap: true } },
      yAxis: { type: 'value', min: 0, ...axis, axisLine: { show: false }, axisLabel: { ...axis.axisLabel, formatter: '{value}%' } },
      series: [{ ...line, data: share.map((s, i) => i <= from ? s : null), lineStyle: { color: C.market, width: 2, type: 'dashed' } },
               { ...line, data: share.map((s, i) => i >= from ? s : null), lineStyle: { color: C.marketText, width: 2 },
                 areaStyle: { color: C.market, opacity: .12 } }],
    }
  }, [trend])
  if (trend.weeks.length < 2) return <p className="py-10 text-center text-sm text-muted">This needs jobs from at least two weeks.</p>
  return <EChart option={option} className="h-56 lg:h-[34rem]" label={`Weekly share of jobs that name ${trend.name}`} />
}
