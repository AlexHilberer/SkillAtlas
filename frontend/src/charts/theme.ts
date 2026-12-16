import { GraphChart, LineChart } from 'echarts/charts'
import { DataZoomComponent, GridComponent, MarkAreaComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([GraphChart, LineChart, DataZoomComponent, GridComponent, MarkAreaComponent, TooltipComponent, CanvasRenderer])

export { echarts }
/** Violet is the market, lime is me, as in index.css. Both pass the palette check on the surface colour. */
export const C = { market: '#9a6fe0', marketText: '#c4a8ff', unfit: '#c9545f', you: '#86aa34', youText: '#bbdc66', ink: '#ededed', muted: '#a8a8a8',
                   faint: '#868686', edge: '#575757', line: '#2b2b2b', surface: '#121212', surface2: '#1c1c1c', page: '#0a0a0a' }
export const FONT = "'Geist Mono Variable', monospace"
export const reducedMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches

export const tooltip = {
  backgroundColor: C.surface2, borderColor: C.edge, borderRadius: 0, borderWidth: 1, padding: [8, 12], confine: true,
  textStyle: { color: C.ink, fontFamily: FONT, fontSize: 12 }, extraCssText: 'box-shadow:0 8px 30px #0008',
}
export const axis = {
  axisLine: { lineStyle: { color: C.line } }, axisTick: { show: false }, splitLine: { lineStyle: { color: C.line, type: [2, 4] as [number, number] } },
  axisLabel: { color: C.muted, fontFamily: FONT, fontSize: 11 },
}
/** Names come from job ads and the model, so they are escaped before they enter a tooltip. */
export const tip = (title: string, ...lines: string[]) =>
  `<b>${echarts.format.encodeHTML(title)}</b>${lines.map(l => `<br><span style="color:${C.muted}">${echarts.format.encodeHTML(l)}</span>`).join('')}`
