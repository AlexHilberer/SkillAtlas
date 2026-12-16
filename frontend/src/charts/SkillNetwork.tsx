import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY } from 'd3-force'
import { useMemo } from 'react'
import type { DeepDive } from '../api'
import { plural } from '../format'
import { useMedia } from '../useMedia'
import { EChart } from './EChart'
import { C, tip, tooltip } from './theme'

type Node = { id: number; name: string; x?: number; y?: number }

/** Calculates positions up front, so that the picture fills the box, labels stay apart and it looks the same every time. */
function place(skills: { id: number; name: string }[], links: DeepDive['links'], [width, height]: [number, number]) {
  const nodes: Node[] = skills.map(s => ({ id: s.id, name: s.name }))
  const ids = new Set(nodes.map(n => n.id))
  const edges = links.filter(l => ids.has(l.a) && ids.has(l.b)).map(l => ({ source: l.a, target: l.b, jobs: l.jobs }))
  const narrow = height / width
  forceSimulation(nodes).stop()
    .force('link', forceLink<Node, typeof edges[number]>(edges).id(n => n.id).distance(90).strength(l => Math.min(.5, l.jobs / 20)))
    .force('charge', forceManyBody().strength(-420)).force('collide', forceCollide(46))
    .force('x', forceX(0).strength(.07 * Math.max(1, narrow))).force('y', forceY(0).strength(.07 * Math.max(1, 1 / narrow))).tick(400)
  const scale = (values: number[], length: number) => { const min = Math.min(...values), span = Math.max(...values) - min || 1; return (v: number) => (v - min) / span * length }
  const x = scale(nodes.map(n => n.x!), width), y = scale(nodes.map(n => n.y!), height)
  return new Map(nodes.map(n => [n.id, { x: x(n.x!), y: y(n.y!) }]))
}

/** Skills that appear in the same ads are linked. Size is demand, blue is in my profile. */
export function SkillNetwork({ d, onSkill }: { d: DeepDive; onSkill: (id: number) => void }) {
  const wide = useMedia('(min-width: 768px)')
  const option = useMemo(() => {
    const shown = new Set(d.skills.slice(0, wide ? d.network_skills : 18).map(s => s.id))
    const linked = new Set(d.links.filter(l => shown.has(l.a) && shown.has(l.b)).flatMap(l => [l.a, l.b]))
    const nodes = d.skills.filter(s => linked.has(s.id))
    const most = Math.max(...nodes.map(n => n.jobs), 1), strongest = Math.max(...d.links.map(l => l.jobs), 1)
    const at = place(nodes, d.links, wide ? [800, 520] : [240, 500])
    const name = new Map(nodes.map(n => [String(n.id), n.name]))
    return {
      tooltip: { ...tooltip, formatter: (p: { dataType: string; data: { id: string; name: string; jobs: number; known: boolean; source: string; target: string } }) =>
        p.dataType === 'edge' ? tip(`${name.get(p.data.source)} + ${name.get(p.data.target)}`, `together in ${plural(p.data.jobs, 'job')}`)
          : tip(p.data.name, `${p.data.jobs} of ${plural(d.total, 'job')}`, p.data.known ? 'in your profile' : 'not in your profile') },
      series: [{
        type: 'graph', layout: 'none', preserveAspect: 'contain', roam: 'move', top: 24, bottom: 34, left: 50, right: 50,
        label: { show: true, position: 'bottom', distance: 3, color: C.ink, fontSize: 11, width: 96, overflow: 'break', lineHeight: 13, textBorderColor: C.surface, textBorderWidth: 3 }, labelLayout: { hideOverlap: true, moveOverlap: 'shiftY' },
        emphasis: { focus: 'adjacency', scale: 1.15, lineStyle: { opacity: .9, color: C.marketText }, label: { fontWeight: 'bold' } },
        blur: { itemStyle: { opacity: .12 }, lineStyle: { opacity: .03 }, label: { opacity: .15 } },
        data: nodes.map(n => ({ id: String(n.id), name: n.name, ...at.get(n.id), jobs: n.jobs, known: n.known, symbolSize: (wide ? 10 : 7) + (wide ? 38 : 24) * Math.sqrt(n.jobs / most),
          itemStyle: { color: n.known ? C.you : C.market, borderColor: C.surface, borderWidth: 2, shadowBlur: 18, shadowColor: n.known ? '#3b9fe066' : '#d98a1f55' } })),
        links: d.links.filter(l => name.has(String(l.a)) && name.has(String(l.b))).map(l => ({ source: String(l.a), target: String(l.b), jobs: l.jobs,
          lineStyle: { color: '#93a0b0', width: .5 + 4 * l.jobs / strongest, opacity: .08 + .4 * l.jobs / strongest, curveness: .12 } })),
      }],
    }
  }, [d, wide])
  return <EChart option={option} className="h-[38rem]" label="Network of skills that are asked for together"
                 onClick={(data, kind) => kind === 'node' && onSkill(Number((data as { id: string }).id))} />
}
