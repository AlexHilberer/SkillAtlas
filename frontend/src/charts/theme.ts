import { GraphChart, HeatmapChart, LineChart, SankeyChart, TreemapChart } from 'echarts/charts'
import { DataZoomComponent, GridComponent, MarkAreaComponent, TooltipComponent, VisualMapComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([GraphChart, HeatmapChart, LineChart, SankeyChart, TreemapChart, DataZoomComponent, GridComponent, MarkAreaComponent,
             TooltipComponent, VisualMapComponent, CanvasRenderer])

export { echarts }
/** Amber is the market, teal is me. Both pass the palette check on the surface colour. */
export const C = { market: '#d98a1f', marketText: '#f4b860', you: '#1fa08f', youText: '#63d2c1', ink: '#efe8d8', muted: '#a3b1ae',
                   faint: '#7b8d8c', line: '#20353d', surface: '#0e1b21', surface2: '#15262d', page: '#08131a' }
export const FONT = "'Instrument Sans Variable', sans-serif"
export const reducedMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches

export const tooltip = {
  backgroundColor: C.surface2, borderColor: '#36515a', borderWidth: 1, padding: [8, 12], confine: true,
  textStyle: { color: C.ink, fontFamily: FONT, fontSize: 12 }, extraCssText: 'border-radius:10px;box-shadow:0 8px 30px #0008',
}
export const axis = {
  axisLine: { lineStyle: { color: C.line } }, axisTick: { show: false }, splitLine: { lineStyle: { color: C.line, type: [2, 4] as [number, number] } },
  axisLabel: { color: C.muted, fontFamily: FONT, fontSize: 11 },
}
/** Names come from job ads and the model, so they are escaped before they enter a tooltip. */
export const tip = (title: string, ...lines: string[]) =>
  `<b>${echarts.format.encodeHTML(title)}</b>${lines.map(l => `<br><span style="color:${C.muted}">${echarts.format.encodeHTML(l)}</span>`).join('')}`
