import { useMemo } from 'react'
import type { History } from '../api'
import { day, plural, shortDay } from '../format'
import { locale, t } from '../i18n'
import { EChart } from './EChart'
import { axis, C, tip, tooltip } from './theme'

export const monthYear = (iso: string) => new Date(iso).toLocaleDateString(locale, { month: 'short', year: 'numeric' })

/** Postings per week or month. The faint line is the filter without what was selected in the charts. */
export function HistoryLine({ history, compare, onPoint, onBlank }: { history: History; compare: boolean; onPoint: (i: number) => void; onBlank: () => void }) {
  const option = useMemo(() => {
    const { points, step, tracking_since: since } = history
    const tracked = since && points.findLast(p => p.date <= since)?.date
    const line = { type: 'line', symbol: 'circle', triggerLineEvent: true }
    return {
      grid: { left: 44, right: 16, top: 24, bottom: 28 },
      tooltip: { ...tooltip, trigger: 'axis', axisPointer: { lineStyle: { color: C.marketText } }, formatter: (p: { dataIndex: number }[]) => {
        const at = points[p[0].dataIndex]
        return tip(step === 'month' ? monthYear(at.date) : t('Week of {date}', { date: day(at.date) }), compare ? t('{n} of {jobs} posted', { n: at.jobs, jobs: plural(at.base, 'job') }) : t('{jobs} posted', { jobs: plural(at.jobs, 'job') })) } },
      xAxis: { type: 'category', data: points.map(p => p.date), boundaryGap: false, ...axis, splitLine: { show: false }, axisLabel: { ...axis.axisLabel, formatter: step === 'month' ? monthYear : shortDay, hideOverlap: true } },
      yAxis: { type: 'value', minInterval: 1, ...axis, axisLine: { show: false } },
      series: [
        ...(compare ? [{ ...line, id: 'base', data: points.map(p => p.base), showSymbol: false, lineStyle: { color: C.faint, width: 1.5, type: [3, 4] }, itemStyle: { color: C.faint } }] : []),
        { ...line, id: 'jobs', data: points.map(p => p.jobs), symbolSize: 8, showSymbol: points.length < 60, itemStyle: { color: C.marketText }, lineStyle: { color: C.marketText, width: 2 },
          areaStyle: { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: `${C.market}66` }, { offset: 1, color: `${C.market}00` }] } },
          markArea: tracked && tracked > points[0].date ? { silent: true, itemStyle: { color: '#ffffff06' }, label: { color: C.faint, position: 'insideTopLeft', fontSize: 11 },
            data: [[{ name: t('Before daily collection'), xAxis: points[0].date }, { xAxis: tracked }]] } : undefined }],
    }
  }, [history, compare])
  return <EChart option={option} className="h-[24rem]" label={history.step === 'month' ? t('Jobs posted per month') : t('Jobs posted per week')} onClick={(_, __, index) => index !== undefined && onPoint(index)} onBlank={onBlank} />
}
