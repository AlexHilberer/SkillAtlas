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

/** Skills that appear in the same ads are linked. Size is demand, lime is in my profile. Chosen skills move to the middle. */
export function SkillNetwork({ d }: { d: DeepDive }) {
  return d.focus.skills.length ? <FocusNetwork key="focus" d={d} /> : <WholeNetwork key="whole" d={d} />
}

/** The chosen skills in the middle, the skills named most often with them around. Closer and thicker means more often together. */
function FocusNetwork({ d }: { d: DeepDive }) {
  const s = useSelection()
  const wide = useMedia('(min-width: 768px)')
  const option = useMemo(() => {
    const [width, height] = wide ? [620, 520] : [300, 300], middle = { x: width / 2, y: height / 2 }
    const focus = d.focus.skills, jobsOf = new Map(focus.map(k => [k.id, k.jobs || 1]))
    const share = new Map<number, number>(), around = new Map<number, { name: string; known: boolean }>()
    for (const l of d.focus.links) {
      if (jobsOf.has(l.b)) continue
      share.set(l.b, Math.max(share.get(l.b) ?? 0, l.jobs / jobsOf.get(l.a)!))
      around.set(l.b, { name: l.name, known: l.known })
    }
    const ring = [...around.keys()].sort((a, b) => share.get(b)! - share.get(a)!).slice(0, wide ? undefined : 8), strongest = Math.max(...share.values(), .01)
    const reach = Math.min(width, height) / 2 - 40
    const at = new Map<number, { x: number; y: number }>(focus.map((k, i) => [k.id, focus.length === 1 ? middle
      : { x: middle.x + 46 * Math.cos(2 * Math.PI * i / focus.length), y: middle.y + 46 * Math.sin(2 * Math.PI * i / focus.length) }]))
    // Alternating sides keep the strongest neighbours apart, so their labels don't collide.
    ring.forEach((id, i) => {
      const angle = -Math.PI / 2 + 2 * Math.PI * (i % 2 ? Math.ceil(i / 2) : -i / 2) / ring.length
      const distance = reach * (.45 + .55 * (1 - share.get(id)! / strongest))
      at.set(id, { x: middle.x + distance * Math.cos(angle), y: middle.y + distance * Math.sin(angle) })
    })
    const color = (known: boolean) => known ? C.you : C.market
    return {
      tooltip: { ...tooltip, formatter: (p: { dataType: string; data: { name: string; tip: string; known: boolean } }) =>
        p.dataType === 'edge' ? '' : tip(p.data.name, p.data.tip, p.data.known ? t('in your profile') : t('not in your profile')) },
      series: [{
        id: 'focus', type: 'graph', layout: 'none', preserveAspect: 'contain', roam: false, top: 24, bottom: 34, left: wide ? 66 : 44, right: wide ? 66 : 44,
        label: { show: true, position: 'bottom', distance: 3, color: C.ink, fontSize: wide ? 11 : 10, lineHeight: 13, textBorderColor: C.surface, textBorderWidth: 3 },
        labelLayout: { hideOverlap: true },
        emphasis: { focus: 'adjacency', lineStyle: { opacity: .9, color: C.marketText } }, blur: { itemStyle: { opacity: .2 }, lineStyle: { opacity: .05 }, label: { opacity: .3 } },
        data: [
          ...focus.map(k => ({ id: String(k.id), name: k.name, known: k.known, ...at.get(k.id), symbolSize: wide ? 54 : 40, tip: plural(k.jobs, 'job'),
            label: { position: 'inside', fontWeight: 'bold', width: wide ? 50 : 38, overflow: 'truncate' },
            itemStyle: { color: color(k.known), borderColor: C.ink, borderWidth: 3, shadowBlur: 24, shadowColor: `${color(k.known)}88` } })),
          ...ring.map(id => {
            const k = around.get(id)!, part = share.get(id)!
            return { id: String(id), name: k.name, known: k.known, ...at.get(id), symbolSize: (wide ? 8 : 6) + (wide ? 26 : 18) * Math.sqrt(part / strongest),
              tip: t('in {share} of the jobs with the skill in the middle', { share: t('{p}%', { p: Math.round(100 * part) }) }),
              label: { formatter: `{b}  ${t('{p}%', { p: Math.round(100 * part) })}`, width: wide ? 130 : 80, overflow: wide ? 'break' : 'truncate' },
              itemStyle: { color: color(k.known), borderColor: C.surface, borderWidth: 2 } }
          }),
        ],
        links: d.focus.links.filter(l => at.has(l.b)).map(l => ({ source: String(l.a), target: String(l.b),
          lineStyle: { color: '#9c9c9c', width: .5 + 5 * l.jobs / jobsOf.get(l.a)! / strongest, opacity: .15 + .45 * l.jobs / jobsOf.get(l.a)! / strongest, curveness: 0 } })),
      }],
    }
  }, [d, wide])
  const names = new Map([...d.focus.skills, ...d.focus.links.map(l => ({ id: l.b, name: l.name }))].map(k => [k.id, k.name]))
  const pick = (id: number) => ({ dim: 'skills' as const, value: id, label: names.get(id) ?? String(id) })
  return (
    <div className="relative">
      <p className="sub mb-1">{t('The skills named most often with {skills}. Closer and thicker means more often together. Select one to add it, select the empty space to see all skills.', { skills: d.focus.skills.map(k => k.name).join(' + ') })}</p>
      <div className="absolute left-0 top-0 z-10">{[...names].map(([id, name]) => <button key={id} aria-pressed={s.has('skills', id)} className="chip sr-only focus-visible:not-sr-only" onClick={() => s.toggle(pick(id))}>{t('{skill} in the network', { skill: name })}</button>)}</div>
      <EChart option={option} className="h-[26rem] md:h-[38rem]" label={t('Network of skills that are asked for together')} onBlank={() => s.clear('skills', [...names.keys()])}
              onClick={(data, kind) => { if (kind !== 'edge') s.toggle(pick(Number((data as { id: string }).id))) }} />
    </div>)
}

function WholeNetwork({ d }: { d: DeepDive }) {
  const s = useSelection()
  const wide = useMedia('(min-width: 768px)')
  const top = JSON.stringify([d.skills.slice(0, wide ? MOST_NODES : 18).map(k => [k.id, k.name]), d.links.map(l => [l.a, l.b, l.base])])
  const at = useMemo(() => {
    const [skills, links] = JSON.parse(top) as [[number, string][], [number, number, number][]]
    const shown = new Set(skills.map(k => k[0])), linked = new Set(links.filter(l => shown.has(l[0]) && shown.has(l[1])).flatMap(l => [l[0], l[1]]))
    return place(skills.filter(k => linked.has(k[0])).map(([id, name]) => ({ id, name })), links.map(([a, b, jobs]) => ({ a, b, jobs })), wide ? [620, 520] : [240, 500])
  }, [top, wide])
  const option = useMemo(() => {
    const nodes = d.skills.filter(k => at.has(k.id)), links = d.links.filter(l => at.has(l.a) && at.has(l.b))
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
