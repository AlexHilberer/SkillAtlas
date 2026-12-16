import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { Category, DeepDive, SkillDemand } from '../api'
import { CATEGORIES, percent, plural } from '../format'
import { useSelection } from '../pages/deepdive/selection'

const SMALLEST = 3, EVERYTHING_BELOW = 40
const TICKS = [0, .02, .05, .1, .2, .3, .4, .6, .8, 1]
const CHARACTER = 6.7, LABEL_HEIGHT = 15, STEP = 7, EDGE = 14, FINGER = 12

type Dot = { skill: SkillDemand; x: number; y: number; r: number; hit: number; label?: 'right' | 'left' }
type Box = [left: number, top: number, right: number, bottom: number]
const overlaps = (a: Box, b: Box) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3]

/** Moves dots up or down until they no longer touch, strongest first, then adds names where there is room. */
function arrange(skills: SkillDemand[], x: (s: SkillDemand) => number, r: (s: SkillDemand) => number, width: number): { dots: Dot[]; height: number } {
  const boxes: Box[] = [], dots: Dot[] = []
  for (const skill of skills) {
    const dot = { skill, x: x(skill), y: 0, r: r(skill), hit: FINGER }
    const box = (): Box => [dot.x - dot.r - 1, dot.y - dot.r - 1, dot.x + dot.r + 1, dot.y + dot.r + 1]
    for (let i = 1; i < 40 && boxes.some(b => overlaps(b, box())); i++) dot.y = (i % 2 ? -1 : 1) * Math.ceil(i / 2) * STEP
    boxes.push(box())
    dots.push(dot)
  }
  for (const dot of dots as Dot[]) {
    dot.hit = Math.max(dot.r, Math.min(FINGER, ...dots.filter(o => o !== dot).map(o => Math.hypot(o.x - dot.x, o.y - dot.y) / 2)))
    const length = dot.skill.name.length * CHARACTER, top = dot.y - LABEL_HEIGHT / 2
    const right: Box = [dot.x + dot.r + 3, top, dot.x + dot.r + 6 + length, top + LABEL_HEIGHT], left: Box = [dot.x - dot.r - 6 - length, top, dot.x - dot.r - 3, top + LABEL_HEIGHT]
    for (const [side, box] of [['right', right], ['left', left]] as const) {
      if (dot.label || box[2] > width || box[0] < 0 || boxes.some(b => overlaps(b, box))) continue
      dot.label = side
      boxes.push(box)
    }
  }
  const reach = Math.max(18, ...dots.map(d => Math.abs(d.y) + d.r))
  return { dots, height: 2 * reach + 12 }
}

/** One lane per category. Further right means more jobs, a bigger dot means required more often. */
export function SkillLanes({ d }: { d: DeepDive }) {
  const s = useSelection()
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useLayoutEffect(() => {
    const observer = new ResizeObserver(([e]) => setWidth(e.contentRect.width))
    observer.observe(box.current!)
    return () => observer.disconnect()
  }, [])
  const { lanes, x, most } = useMemo(() => {
    const share = (k: SkillDemand) => k.jobs / (d.total || 1)
    const shown = d.skills.filter(k => k.base >= SMALLEST || d.base_total < EVERYTHING_BELOW)
    const most = Math.max(...shown.map(share), .05), strongest = Math.max(...shown.map(k => k.required), 1)
    const x = (value: number) => EDGE + (width - 2 * EDGE) * Math.sqrt(value / most)
    const r = (k: SkillDemand) => 3.5 + (width < 600 ? 6 : 9) * Math.sqrt(Math.min(k.required, k.jobs) / strongest)
    return { x, most, lanes: (Object.keys(CATEGORIES) as Category[]).flatMap(category => {
      const own = shown.filter(k => k.category === category).sort((a, b) => b.jobs - a.jobs)
      return own.length ? [{ category, ...arrange(own.filter(k => k.jobs), k => x(share(k)), r, width) }] : []
    }) }
  }, [d, width])
  const choosing = s.uses('skills')
  return (
    <div ref={box} className="relative">
      <div className="relative h-5 font-mono text-[10px] text-faint" aria-hidden>{width > 0 && TICKS.filter(t => t <= most && (width > 600 || t !== .02)).map(t => (
        <span key={t} className="absolute -translate-x-1/2" style={{ left: t ? x(t) : EDGE }}>{Math.round(t * 100)}%</span>))}</div>
      {width > 0 && lanes.map(lane => (
        <section key={lane.category} aria-label={CATEGORIES[lane.category]} className="border-t border-line">
          <h3 className="sub pt-1.5 font-mono">{CATEGORIES[lane.category]}</h3>
          <div className="relative transition-[height] duration-500" style={{ height: lane.height }}>
            {TICKS.filter(t => t <= most).map(t => <span key={t} className="absolute inset-y-0 w-px bg-line/60" style={{ left: t ? x(t) : EDGE }} aria-hidden />)}
            {lane.dots.map(({ skill, x: left, y, r, hit, label }) => {
              const selected = s.has('skills', skill.id)
              return (
                <button key={skill.id} aria-pressed={selected} aria-label={`${skill.name}: ${skill.jobs} of ${plural(d.total, 'job')}`}
                        title={`${skill.name}\n${skill.jobs} of ${plural(d.total, 'job')} (${percent(skill.jobs, d.total)}), required in ${skill.required}\n${skill.known ? 'In your profile' : 'Not in your profile'}`}
                        className={`group absolute left-0 top-1/2 z-[1] transition-[transform,opacity] duration-500 hover:z-10 hover:opacity-100 ${choosing && !selected ? 'opacity-60' : ''}`}
                        style={{ width: 2 * r, height: 2 * r, transform: `translate(${left - r}px, ${y - r}px)` }} onClick={() => s.toggle({ dim: 'skills', value: skill.id, label: skill.name })}>
                  <span className="absolute rounded-full" style={{ inset: r - hit }} />
                  <span className={`relative block size-full rounded-full ${skill.known ? 'bg-you' : 'bg-market'} ${selected ? 'outline-2 outline-offset-2 outline-ink' : 'group-hover:outline-2 group-hover:outline-offset-2 group-hover:outline-faint'}`} />
                  <span className={`absolute top-1/2 -translate-y-1/2 whitespace-nowrap font-mono text-[11px] leading-[15px] ${label === 'left' ? 'right-full mr-1' : 'left-full ml-1'} ${label ? '' : 'pointer-events-none hidden bg-surface-2 px-1 group-hover:block group-focus-visible:block'} ${selected ? 'font-semibold' : ''}`}>{skill.name}</span>
                </button>)
            })}
          </div>
        </section>))}
      <p className="sub mt-3">Further right: more jobs name it. Bigger: required more often. Skills that no job in your selection names are hidden.</p>
    </div>
  )
}
