import { useMemo } from 'react'
import type { History } from '../api'
import { day, plural } from '../format'
import { EChart } from './EChart'
import { axis, C, tip, tooltip } from './theme'

const monthYear = (iso: string) => new Date(iso).toLocaleDateString('en-GB', { month: 'short', year: 'numeric' })

/** Postings per week or month. Zooming with the handles stays within the chosen span. */
export function HistoryLine({ history }: { history: History }) {
  const option = useMemo(() => {
    const { points, step, tracking_since: since } = history
    const tracked = since && points.findLast(p => p.date <= since)?.date
    return {
      grid: { left: 44, right: 16, top: 24, bottom: 66 },
      tooltip: { ...tooltip, trigger: 'axis', axisPointer: { lineStyle: { color: C.marketText } }, formatter: (p: { dataIndex: number }[]) => {
        const at = points[p[0].dataIndex]
        return tip(step === 'month' ? monthYear(at.date) : `Week of ${day(at.date)}`, `${plural(at.jobs, 'job')} posted`) } },
      xAxis: { type: 'category', data: points.map(p => p.date), boundaryGap: false, ...axis, splitLine: { show: false }, axisLabel: { ...axis.axisLabel, formatter: monthYear, hideOverlap: true } },
      yAxis: { type: 'value', minInterval: 1, ...axis, axisLine: { show: false } },
      dataZoom: [{ type: 'inside', zoomOnMouseWheel: 'ctrl' }, { type: 'slider', height: 22, bottom: 6, borderColor: C.line, fillerColor: '#d98a1f22', moveHandleSize: 0,
        handleStyle: { color: C.marketText, borderColor: C.marketText }, textStyle: { color: C.muted, fontSize: 10 }, labelFormatter: (_: number, v: string) => v ? monthYear(v) : '',
        dataBackground: { lineStyle: { color: C.market, opacity: .5 }, areaStyle: { color: C.market, opacity: .15 } }, selectedDataBackground: { lineStyle: { color: C.market }, areaStyle: { color: C.market, opacity: .3 } } }],
      series: [{ type: 'line', data: points.map(p => p.jobs), symbol: 'circle', symbolSize: 7, showSymbol: points.length < 60, itemStyle: { color: C.marketText }, lineStyle: { color: C.marketText, width: 2 },
        areaStyle: { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: '#d98a1f66' }, { offset: 1, color: '#d98a1f00' }] } },
        markArea: tracked && tracked > points[0].date ? { silent: true, itemStyle: { color: '#ffffff06' }, label: { color: C.faint, position: 'insideTopLeft', fontSize: 11 },
          data: [[{ name: 'Before daily collection', xAxis: points[0].date }, { xAxis: tracked }]] } : undefined }],
    }
  }, [history])
  return <EChart option={option} className="h-[28rem]" label={`Jobs posted per ${history.step}`} />
}
