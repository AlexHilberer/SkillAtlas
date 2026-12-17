import { useMemo } from 'react'
import type { Overview } from '../api'
import { day, plural, shortDay } from '../format'
import { t } from '../i18n'
import { EChart } from './EChart'
import { axis, C, tip, tooltip } from './theme'

/** Postings per day with a 7-day average. The time before daily collection is marked, because closed ads are missing there. */
export function DailyLine({ daily, since }: { daily: Overview['daily']; since: string | null }) {
  const option = useMemo(() => {
    const average = daily.map((_, i) => {
      const week = daily.slice(Math.max(0, i - 6), i + 1)
      return Math.round(10 * week.reduce((sum, d) => sum + d.jobs, 0) / week.length) / 10
    })
    return {
      grid: { left: 34, right: 12, top: 24, bottom: 64 },
      tooltip: { ...tooltip, trigger: 'axis', axisPointer: { lineStyle: { color: C.marketText } },
                 formatter: (p: { dataIndex: number }[]) => tip(day(daily[p[0].dataIndex].date), t('{jobs} posted', { jobs: plural(daily[p[0].dataIndex].jobs, 'job') }), t('7-day average {n}', { n: average[p[0].dataIndex] })) },
      xAxis: { type: 'category', data: daily.map(d => d.date), boundaryGap: false, ...axis, splitLine: { show: false },
               axisLabel: { ...axis.axisLabel, formatter: shortDay, hideOverlap: true } },
      yAxis: { type: 'value', minInterval: 1, ...axis, axisLine: { show: false } },
      dataZoom: [{ type: 'inside', zoomOnMouseWheel: 'ctrl' }, {
        type: 'slider', height: 22, bottom: 6, borderColor: C.line, fillerColor: `${C.market}22`, handleStyle: { color: C.marketText, borderColor: C.marketText },
        moveHandleSize: 0, textStyle: { color: C.muted, fontSize: 10 }, labelFormatter: (_: number, v: string) => v ? shortDay(v) : '',
        dataBackground: { lineStyle: { color: C.market, opacity: .5 }, areaStyle: { color: C.market, opacity: .15 } },
        selectedDataBackground: { lineStyle: { color: C.market }, areaStyle: { color: C.market, opacity: .3 } } }],
      series: [
        { name: t('Jobs'), type: 'line', data: daily.map(d => d.jobs), symbol: 'circle', symbolSize: 5, showSymbol: false, step: false,
          lineStyle: { color: C.market, width: 1.2, opacity: .65 }, itemStyle: { color: C.market },
          areaStyle: { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: `${C.market}55` }, { offset: 1, color: `${C.market}00` }] } },
          markArea: since && since > daily[0].date ? {
            silent: true, itemStyle: { color: '#ffffff07' }, label: { color: C.faint, position: 'insideTopLeft', fontSize: 11 },
            data: [[{ name: t('Before daily collection: ads that were already closed are missing'), xAxis: daily[0].date }, { xAxis: since }]] } : undefined },
        { name: t('7-day average'), type: 'line', data: average, smooth: .35, symbol: 'none', lineStyle: { color: C.ink, width: 2 }, itemStyle: { color: C.ink } }],
    }
  }, [daily, since])
  return (
    <div>
      <EChart option={option} label={t('Jobs posted per day')} className="h-72" />
      <p className="sub mt-2 flex flex-wrap gap-x-4"><span><i className="mr-1.5 inline-block h-0.5 w-4 bg-market align-middle" />{t('jobs per day')}</span>
        <span><i className="mr-1.5 inline-block h-0.5 w-4 bg-ink align-middle" />{t('7-day average')}</span><span>{t('Drag the handles to zoom')}</span></p>
    </div>
  )
}
