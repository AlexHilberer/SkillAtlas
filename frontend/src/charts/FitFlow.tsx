import { useMemo, type CSSProperties } from 'react'
import type { DeepDive } from '../api'
import { industryName, plural, QUALIFICATION, SENIORITY } from '../format'
import { t } from '../i18n'
import { useSelection, type Pick } from '../pages/deepdive/selection'
import { useMedia } from '../useMedia'
import { C } from './theme'

const INDUSTRIES = 10, NODE = 9, GAP = 10, OTHER = 'other'
const FIT = { qualified: C.you, stretch: C.market, not_yet: C.unfit, unclear: 'url(#unclear)' }
/** Filled, because a thick curved line gets spikes. */
function band(x0: number, y0: number, x1: number, y1: number, h: number) {
  const m = (x0 + x1) / 2, r = h / 2
  return `M${x0} ${y0 - r}C${m} ${y0 - r} ${m} ${y1 - r} ${x1} ${y1 - r}L${x1} ${y1 + r}C${m} ${y1 + r} ${m} ${y0 + r} ${x0} ${y0 + r}Z`
}
type Node = { key: string; label: string; picks: Pick[]; jobs: number; base: number; count: number; y: number; h: number; colour: string }

/** From the industry over the level to my fit. The faint bands are all jobs, the bright part is the selection.
 *  The numbers ignore the selection in their own column, so they show what another click would add. */
export function FitFlow({ d }: { d: DeepDive }) {
  const s = useSelection()
  const wide = useMedia('(min-width: 768px)')
  const [width, height, side] = wide ? [1120, 480, 250] : [360, 600, 106]
  const { columns, bands } = useMemo(() => {
    const top = new Set(d.industries.items.filter(i => i.name !== 'none').toSorted((a, b) => b.base - a.base).slice(0, INDUSTRIES).map(i => i.name))
    const flow = d.flow.map(f => ({ ...f, group: top.has(f.industry) ? f.industry : OTHER }))
    const others = [...new Set(flow.filter(f => f.group === OTHER).map(f => f.industry))]
    const keys = [[...top, OTHER], [...Object.keys(SENIORITY), 'none'], Object.keys(FIT)]
    const of = [(f: typeof flow[number]) => f.group, (f: typeof flow[number]) => f.level, (f: typeof flow[number]) => f.fit as string]
    const counts = [d.industries, d.levels, d.fit].map(chart => new Map(chart.items.map(i => [i.name, i.jobs])))
    const total = flow.reduce((n, f) => n + f.base, 0) || 1
    const used = keys.map((column, c) => column.filter(k => flow.some(f => of[c](f) === k)))
    const unit = (height - GAP * (Math.max(...used.map(c => c.length)) - 1)) / total
    const columns = used.map((column, c) => {
      let y = (height - total * unit - GAP * (column.length - 1)) / 2
      return column.map((key): Node => {
        const own = flow.filter(f => of[c](f) === key), base = own.reduce((n, f) => n + f.base, 0)
        const label = c === 0 ? key === OTHER ? t('Smaller or no industry') : industryName(key) : c === 1 ? SENIORITY[key] ?? t('Not stated') : QUALIFICATION[key as keyof typeof FIT].label
        const picks: Pick[] = c === 0 ? (key === OTHER ? others : [key]).map(v => ({ dim: 'industries', value: v, label: industryName(v) })) : [{ dim: c === 1 ? 'levels' : 'fit', value: key, label }]
        const count = picks.reduce((n, p) => n + (counts[c].get(String(p.value)) ?? 0), 0)
        const node = { key, label, picks, base, count, jobs: own.reduce((n, f) => n + f.jobs, 0), y, h: base * unit, colour: c === 2 ? FIT[key as keyof typeof FIT] : C.market }
        y += node.h + GAP
        return node
      })
    })
    const bands = [0, 1].flatMap(c => {
      const left = new Map(columns[c].map(n => [n.key, n.y])), right = new Map(columns[c + 1].map(n => [n.key, n.y]))
      return columns[c].flatMap(a => columns[c + 1].flatMap(b => {
        const own = flow.filter(f => of[c](f) === a.key && of[c + 1](f) === b.key), base = own.reduce((n, f) => n + f.base, 0), jobs = own.reduce((n, f) => n + f.jobs, 0)
        if (!base) return []
        const h = base * unit, y0 = left.get(a.key)! + h / 2, y1 = right.get(b.key)! + h / 2
        left.set(a.key, y0 + h / 2); right.set(b.key, y1 + h / 2)
        return [{ c, a, b, base, jobs, h, y0, y1, colour: c === 1 ? b.colour : C.market }]
      }))
    })
    return { columns, bands }
  }, [d, height])
  const at = wide ? [side, width / 2, width - side] : [side, 158, 272]
  const shown = (picks: Pick[]) => picks.every(p => s.has(p.dim, p.value))
  return (
    <svg viewBox={`0 0 ${width} ${height + 24}`} className="block w-full" role="group" aria-label={t('From industry over level to your fit')}>
      <defs><pattern id="unclear" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="#3d3d3d" /><rect width="2" height="6" fill="#a3a3a3" /></pattern></defs>
      {[t('Industry'), t('Level'), t('Your fit')].map((title, c) => <text key={title} x={at[c]} y={11} textAnchor={c === 0 ? 'end' : c === 1 ? 'middle' : 'start'} className="fill-faint font-mono text-[11px]">{title}</text>)}
      <g transform="translate(0 24)">
        {bands.map(({ c, a, b, base, jobs, h, y0, y1, colour }) => {
          const x0 = at[c] + NODE / 2, x1 = at[c + 1] - NODE / 2, selected = band(x0, y0, x1, y1, h * jobs / base)
          return (
            <g key={`${c}${a.key}${b.key}`} className="group cursor-pointer" fill={colour} onClick={() => s.toggle(...a.picks, ...b.picks)}>
              <title>{`${a.label} → ${b.label}: ${s.isEmpty ? plural(base, 'job') : t('{n} of {jobs}', { n: jobs, jobs: plural(base, 'job') })}`}</title>
              <path d={band(x0, y0, x1, y1, Math.max(1, h))} opacity={.1} className="group-hover:opacity-30" />
              <path d={selected} opacity={.5} className="transition-[d] duration-500" style={{ d: `path("${selected}")` } as CSSProperties} />
            </g>)
        })}
        {columns.flatMap((column, c) => column.map(n => (
          <g key={`${c}${n.key}`} role="button" tabIndex={0} aria-pressed={shown(n.picks)} aria-label={`${n.label}: ${t('{n} of {jobs}', { n: n.count, jobs: plural(n.base, 'job') })}`} className="group cursor-pointer outline-none" onClick={() => s.toggle(...n.picks)}
             onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); s.toggle(...n.picks) } }}>
            {c === 0 && n.key === OTHER && <title>{n.picks.map(p => p.label).join(', ')}</title>}
            <rect x={c === 0 ? 0 : at[c] - 60} y={n.y - GAP / 2} width={c === 1 ? 120 : c === 0 ? side : width - at[2] + 60} height={n.h + GAP} fill="transparent" />
            <rect x={at[c] - NODE / 2} y={n.y} width={NODE} height={Math.max(2, n.h)} fill={n.colour} opacity={.3} />
            <rect x={at[c] - NODE / 2} y={n.y} width={NODE} height={Math.max(n.jobs ? 2 : 0, n.h * n.jobs / n.base)} fill={n.colour} className="transition-[height] duration-500" />
            {<rect x={at[c] - NODE / 2 - 3} y={n.y - 3} width={NODE + 6} height={Math.max(2, n.h) + 6} className={`fill-none stroke-ink ${shown(n.picks) ? '' : 'opacity-0 group-hover:opacity-50 group-focus-visible:opacity-100'}`} strokeWidth={1.5} />}
            <text x={at[c] + [-12, 12, 12][c]} y={n.y + n.h / 2 + 4} textAnchor={c === 0 ? 'end' : 'start'} strokeWidth={4} className={`stroke-surface font-mono [paint-order:stroke] ${wide ? 'text-[12px]' : 'text-[10px]'} ${n.count ? 'fill-ink' : 'fill-faint'}`}>
              {!wide && c === 0 && n.label.length > 11 ? `${n.label.slice(0, 10).trim()}…` : n.label}<tspan className="fill-muted"> {n.count}</tspan></text>
          </g>)))}
      </g>
    </svg>
  )
}
