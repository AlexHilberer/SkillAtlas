import { GraphChart, HeatmapChart, LineChart, SankeyChart, TreemapChart } from 'echarts/charts'
import { DataZoomComponent, GridComponent, MarkAreaComponent, TooltipComponent, VisualMapComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([GraphChart, HeatmapChart, LineChart, SankeyChart, TreemapChart, DataZoomComponent, GridComponent, MarkAreaComponent,
             TooltipComponent, VisualMapComponent, CanvasRenderer])

export { echarts }
/** Amber is the market, blue is me. Both pass the palette check on the surface colour. */
export const C = { market: '#d98a1f', marketText: '#ffb84d', you: '#3b9fe0', youText: '#82c9f7', ink: '#e9ecef', muted: '#a0a9b4',
                   faint: '#7c8693', line: '#272d35', surface: '#101317', surface2: '#191d23', page: '#090b0e' }
export const FONT = "'Geist Mono Variable', monospace"
export const reducedMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches

export const tooltip = {
  backgroundColor: C.surface2, borderColor: '#4a5462', borderRadius: 0, borderWidth: 1, padding: [8, 12], confine: true,
  textStyle: { color: C.ink, fontFamily: FONT, fontSize: 12 }, extraCssText: 'box-shadow:0 8px 30px #0008',
}
export const axis = {
  axisLine: { lineStyle: { color: C.line } }, axisTick: { show: false }, splitLine: { lineStyle: { color: C.line, type: [2, 4] as [number, number] } },
  axisLabel: { color: C.muted, fontFamily: FONT, fontSize: 11 },
}
/** Names come from job ads and the model, so they are escaped before they enter a tooltip. */
export const tip = (title: string, ...lines: string[]) =>
  `<b>${echarts.format.encodeHTML(title)}</b>${lines.map(l => `<br><span style="color:${C.muted}">${echarts.format.encodeHTML(l)}</span>`).join('')}`
