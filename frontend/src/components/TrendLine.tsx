import { useState } from 'react'
import type { Trend } from '../api'
import { day, percent } from '../format'

const W = 640, H = 180, LEFT = 36, RIGHT = 44, TOP = 10, BOTTOM = 24

/** Weekly share of jobs that name one skill. */
export function TrendLine({ trend }: { trend: Trend }) {
  const [hover, setHover] = useState<number | null>(null)
  const weeks = trend.weeks
  if (weeks.length < 2) return <p className="py-6 text-sm text-muted">A trend needs jobs from at least two weeks. It builds up with every daily run.</p>
  const share = weeks.map(w => w.jobs / w.total)
  const top = Math.max(0.1, Math.ceil(Math.max(...share) * 10) / 10)
  const x = (i: number) => LEFT + i * (W - LEFT - RIGHT) / (weeks.length - 1)
  const y = (v: number) => TOP + (1 - v / top) * (H - TOP - BOTTOM)
  const exact = weeks.findIndex(w => !w.approximate)
  const path = (from: number, to: number) => share.slice(from, to).map((v, i) => `${i ? 'L' : 'M'}${x(from + i)},${y(v)}`).join('')
  const shown = hover ?? weeks.length - 1
  const move = (clientX: number, box: DOMRect) => {
    const i = Math.round(((clientX - box.left) / box.width * W - LEFT) / (W - LEFT - RIGHT) * (weeks.length - 1))
    setHover(Math.min(weeks.length - 1, Math.max(0, i)))
  }
  return (
    <figure>
      <figcaption className="mb-1 text-xs text-muted" aria-live="polite">
        Week of {day(weeks[shown].week)}: {weeks[shown].jobs} of {weeks[shown].total} jobs ({percent(weeks[shown].jobs, weeks[shown].total)})
        {weeks[shown].approximate && ', approximate because the skill was learned later'}
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`Weekly share of jobs that name ${trend.name}`}
           onPointerMove={e => move(e.clientX, e.currentTarget.getBoundingClientRect())} onPointerLeave={() => setHover(null)}>
        {[0, top / 2, top].map(v => (
          <g key={v}><line x1={LEFT} x2={W - RIGHT} y1={y(v)} y2={y(v)} className="stroke-line" />
            <text x={LEFT - 6} y={y(v) + 4} textAnchor="end" className="fill-muted text-[11px]">{Math.round(v * 100)}%</text></g>))}
        <text x={LEFT} y={H - 6} className="fill-muted text-[11px]">{day(weeks[0].week)}</text>
        <text x={W - RIGHT} y={H - 6} textAnchor="end" className="fill-muted text-[11px]">{day(weeks[weeks.length - 1].week)}</text>
        {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={TOP} y2={H - BOTTOM} className="stroke-faint" />}
        {exact !== 0 && <path d={path(0, exact < 0 ? weeks.length : exact + 1)} className="fill-none stroke-accent opacity-50" strokeWidth={2} strokeDasharray="5 4" />}
        {exact >= 0 && <path d={path(exact, weeks.length)} className="fill-none stroke-accent" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />}
        <circle cx={x(shown)} cy={y(share[shown])} r={5} className="fill-accent stroke-surface" strokeWidth={2} />
        {hover === null && <text x={x(shown) + 9} y={y(share[shown]) + 4} className="fill-ink text-[12px]">{percent(weeks[shown].jobs, weeks[shown].total)}</text>}
      </svg>
    </figure>
  )
}
