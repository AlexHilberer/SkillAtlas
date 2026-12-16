import { useMemo } from 'react'
import type { Pipeline } from '../api'
import { siteName, STATUS } from '../format'
import { EChart } from './EChart'
import { C, tip, tooltip } from './theme'

/** Ads on the left, real jobs on the right. */
export function PipelineFlow({ p }: { p: Pipeline }) {
  const option = useMemo(() => {
    const sites = p.sources.map(s => siteName(s.site))
    const links = [
      ...p.sources.flatMap((s, i) => [
        { source: sites[i], target: 'Real jobs', value: s.jobs }, { source: sites[i], target: 'Repeated ads', value: s.repeated },
        { source: sites[i], target: 'Waiting for text', value: s.waiting }]),
      ...p.status.map(s => ({ source: 'Real jobs', target: STATUS[s.name].label, value: s.jobs })),
    ].filter(l => l.value)
    const color: Record<string, string> = { 'Real jobs': C.marketText, 'Repeated ads': C.faint, 'Waiting for text': '#4d5764', [STATUS.open.label]: C.you, [STATUS.offline.label]: C.faint, [STATUS.retired.label]: C.faint }
    const names = [...new Set(links.flatMap(l => [l.source, l.target]))]
    return {
      tooltip: { ...tooltip, formatter: (t: { dataType: string; name: string; value: number; data: { source: string; target: string } }) =>
        t.dataType === 'edge' ? tip(`${t.data.source} → ${t.data.target}`, String(t.value)) : tip(t.name, String(t.value)) },
      series: [{ type: 'sankey', left: 4, right: 180, top: 10, bottom: 10, nodeWidth: 12, nodeGap: 22, draggable: false, emphasis: { focus: 'adjacency' },
                 label: { color: C.ink, fontSize: 12, formatter: (n: { name: string; value: number }) => `${n.name}  ${n.value}` },
                 lineStyle: { color: 'gradient', opacity: .3, curveness: .55 },
                 data: names.map(name => ({ name, itemStyle: { color: color[name] ?? C.market, borderWidth: 0 } })), links }],
    }
  }, [p])
  return <EChart option={option} className="h-72" label="Flow from scraped ads to real jobs" />
}
