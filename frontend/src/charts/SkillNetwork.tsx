import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY } from 'd3-force'
import { useMemo } from 'react'
import type { DeepDive } from '../api'
import { plural } from '../format'
import { t } from '../i18n'
import { useSelection } from '../pages/deepdive/selection'
import { useMedia } from '../useMedia'
import { EChart } from './EChart'
import { C, tip, tooltip } from './theme'

const MOST_NODES = 26
type Node = { id: number; name: string; x?: number; y?: number }

/** Calculates positions up front, so that the picture fills the box, labels stay apart and it looks the same every time. */
function place(skills: { id: number; name: string }[], links: { a: number; b: number; jobs: number }[], [width, height]: [number, number]) {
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

/** Links in the chosen jobs, plus those of the chosen skills to their closest skills. */
function linksOf(d: DeepDive) {
  const seen = new Set(d.links.map(l => `${l.a}-${l.b}`))
  const extra = d.focus.links.map(l => ({ a: Math.min(l.a, l.b), b: Math.max(l.a, l.b), jobs: l.jobs, base: l.jobs })).filter(l => !seen.has(`${l.a}-${l.b}`) && seen.add(`${l.a}-${l.b}`))
  return [...d.links, ...extra]
}

/** What to lay out: the most asked skills, or the chosen skills with their closest ones. */
function graph(d: DeepDive, wide: boolean): [[number, string][], [number, number, number][]] {
  if (!d.focus.skills.length) return [d.skills.slice(0, wide ? MOST_NODES : 18).map(k => [k.id, k.name]), d.links.map(l => [l.a, l.b, l.base])]
  const close = d.focus.links.toSorted((x, y) => y.jobs - x.jobs).map(l => l.b)
  const ids = new Set([...d.focus.skills.map(k => k.id), ...close.slice(0, wide ? undefined : 8)])
  return [d.skills.filter(k => ids.has(k.id)).map(k => [k.id, k.name]), linksOf(d).filter(l => ids.has(l.a) && ids.has(l.b)).map(l => [l.a, l.b, l.jobs])]
}

/** Skills that appear in the same ads are linked. Size is demand, lime is in my profile.
 * Without chosen skills the places stay when something is selected; with them, only they and their closest skills are laid out. */
export function SkillNetwork({ d }: { d: DeepDive }) {
  const s = useSelection()
  const wide = useMedia('(min-width: 768px)')
  const top = JSON.stringify(graph(d, wide))
  const at = useMemo(() => {
    const [skills, links] = JSON.parse(top) as ReturnType<typeof graph>
    const shown = new Set(skills.map(k => k[0])), linked = new Set(links.filter(l => shown.has(l[0]) && shown.has(l[1])).flatMap(l => [l[0], l[1]]))
    return place(skills.filter(k => linked.has(k[0])).map(([id, name]) => ({ id, name })), links.map(([a, b, jobs]) => ({ a, b, jobs })), wide ? [620, 520] : [240, 500])
  }, [top, wide])
  const option = useMemo(() => {
    const nodes = d.skills.filter(k => at.has(k.id)), links = linksOf(d).filter(l => at.has(l.a) && at.has(l.b))
    const most = Math.max(...nodes.map(n => n.jobs), 1), strongest = Math.max(...links.map(l => l.jobs), 1)
    const name = new Map(nodes.map(n => [String(n.id), n.name]))
    return {
      tooltip: { ...tooltip, formatter: (p: { dataType: string; data: { id: string; name: string; jobs: number; known: boolean; source: string; target: string } }) =>
        p.dataType === 'edge' ? tip(`${name.get(p.data.source)} + ${name.get(p.data.target)}`, t('together in {jobs}', { jobs: plural(p.data.jobs, 'job') }))
          : tip(p.data.name, t('{n} of {jobs}', { n: p.data.jobs, jobs: plural(d.total, 'job') }), p.data.known ? t('in your profile') : t('not in your profile')) },
      series: [{
        id: 'network', type: 'graph', layout: 'none', preserveAspect: 'contain', roam: false, top: 24, bottom: 34, left: 66, right: 66,
        label: { show: true, position: 'bottom', distance: 3, color: C.ink, ...(wide ? { fontSize: 11, width: 130, overflow: 'break' } : { fontSize: 10, width: 76, overflow: 'truncate' }), lineHeight: 13, textBorderColor: C.surface, textBorderWidth: 3 }, labelLayout: { hideOverlap: true, moveOverlap: 'shiftY' },
        emphasis: { focus: 'adjacency', scale: 1.15, lineStyle: { opacity: .9, color: C.marketText }, label: { fontWeight: 'bold' } },
        blur: { itemStyle: { opacity: .12 }, lineStyle: { opacity: .03 }, label: { opacity: .15 } },
        data: nodes.map(n => {
          const selected = s.has('skills', n.id)
          return { id: String(n.id), name: n.name, ...at.get(n.id), jobs: n.jobs, known: n.known, symbolSize: n.jobs ? (wide ? 10 : 7) + (wide ? 38 : 24) * Math.sqrt(n.jobs / most) : 5,
            label: { color: n.jobs ? C.ink : C.faint, fontWeight: selected ? 'bold' : 'normal' },
            itemStyle: { color: n.jobs ? n.known ? C.you : C.market : C.line, borderColor: selected ? C.ink : C.surface, borderWidth: selected ? 3 : 2, shadowBlur: n.jobs ? 18 : 0, shadowColor: `${n.known ? C.you : C.market}66` } }
        }),
        links: links.map(l => ({ source: String(l.a), target: String(l.b), jobs: l.jobs,
          lineStyle: { color: '#9c9c9c', width: .5 + 4 * l.jobs / strongest, opacity: l.jobs ? .08 + .4 * l.jobs / strongest : .02, curveness: .12 } })),
      }],
    }
  }, [d, wide, at, s])
  const pick = (id: string) => ({ dim: 'skills' as const, value: Number(id), label: d.skills.find(k => k.id === Number(id))!.name })
  return (
    <div className="relative">
      {/* The canvas has no focusable parts, so the keyboard gets these buttons. */}
      <div className="absolute left-0 top-0 z-10">{d.skills.filter(k => at.has(k.id)).map(k => <button key={k.id} aria-pressed={s.has('skills', k.id)} className="chip sr-only focus-visible:not-sr-only" onClick={() => s.toggle(pick(String(k.id)))}>{t('{skill} in the network', { skill: k.name })}</button>)}</div>
      <EChart keep option={option} className="h-[40rem]" label={t('Network of skills that are asked for together')} onBlank={() => s.clear('skills', d.skills.map(k => k.id))}
                 onClick={(data, kind) => { const p = data as { id: string; source: string; target: string }; s.toggle(...(kind === 'edge' ? [p.source, p.target] : [p.id]).map(pick)) }} />
    </div>)
}
