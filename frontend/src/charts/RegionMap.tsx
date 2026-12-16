import { geoGraticule, geoPath } from 'd3-geo'
import type { Feature, FeatureCollection } from 'geojson'
import { useEffect, useMemo, useRef, useState, type PointerEvent } from 'react'
import type { CityJobs } from '../api'
import { plural } from '../format'
import region from '../geo/region.json'
import { useMedia } from '../useMedia'
import { coordinates, mapView } from './projection'
import { useGlide, useTerrain } from './useTerrain'

type Area = Feature & { properties: { name: string; group: 'saarland' | 'luxembourg' | 'neighbour' } }
const AREAS = (region as unknown as FeatureCollection).features as Area[]
const COUNTRY_LABELS: [string, number, number][] = [['LUXEMBOURG', 6.05, 49.93], ['SAARLAND', 6.98, 49.5]]
const NEIGHBOURS: [string, number, number][] = [['FRANCE', 6.45, 49.2], ['BELGIUM', 5.6, 49.85], ['RHINELAND-PALATINATE', 6.95, 49.95]]
const NOTHING = new Map<number, number>()
const NEW_DAYS = 7

/** Job density drawn as terrain. `age` hides jobs posted fewer days ago than that, `live` starts the drawing. */
export function RegionMap({ cities, age, live, onCity }: { cities: CityJobs[]; age: number; live: boolean; onCity: (id: number) => void }) {
  const wide = useMedia('(min-width: 768px)')
  const [hover, setHover] = useState<number>()
  const [inView, setInView] = useState(true)
  const svg = useRef<SVGSVGElement>(null)
  const cross = useRef<SVGGElement>(null)
  useEffect(() => {
    const observer = new IntersectionObserver(([e]) => setInView(e.isIntersecting))
    observer.observe(svg.current!)
    return () => observer.disconnect()
  }, [])

  const view = useMemo(() => {
    const { width, height, projection } = mapView(wide), path = geoPath(projection)
    return { width, height, projection,
             areas: AREAS.map(a => ({ d: path(a) ?? '', near: a.properties.group !== 'neighbour' })),
             graticule: path(geoGraticule().extent([[4, 48], [9, 51.5]]).step([.25, .25]).precision(.1)()) ?? '' }
  }, [wide])
  // Towns that a filter removed stay known, so that they can fade out.
  const [known] = useState(() => new Map<number, CityJobs>())
  const towns = useMemo(() => {
    cities.forEach(c => known.set(c.id, c))
    return [...known.values()].map(c => { const [x, y] = view.projection([c.lon, c.lat])!; return { ...c, x, y } })
  }, [cities, known, view])
  const all = useMemo(() => new Map(cities.map(c => [c.id, c.jobs])), [cities])
  const target = useMemo(() => !live ? NOTHING : new Map(cities.map(c => [c.id, c.ages.filter(a => a >= age).length])), [cities, age, live])
  const jobs = useGlide(target)
  const terrain = useTerrain(towns, jobs, all, [view.width, view.height], wide ? 30 : 20)

  const most = Math.max(...cities.map(c => c.jobs), 1)
  const radius = (id: number) => { const n = jobs.get(id) ?? 0; return n <= 0 ? 0 : (wide ? 2.5 + 10 * Math.sqrt(n / most) : 2 + 7 * Math.sqrt(n / most)) * Math.min(1, n) }
  const now = new Map(cities.map(c => [c.id, c]))
  const ranked = towns.filter(t => target.get(t.id)).sort((a, b) => target.get(b.id)! - target.get(a.id)!)
  const named = ranked.filter((p, i) => i < (wide ? 7 : 4) && !ranked.slice(0, i).some(q => Math.abs(q.y - p.y) < 20 && Math.abs(q.x - p.x) < 130))
  const label = (text: string, lon: number, lat: number, className: string) => {
    const [x, y] = view.projection([lon, lat])!
    return <text key={text} x={x} y={y} textAnchor="middle" className={`font-mono ${className}`}>{text}</text>
  }

  function follow(e: PointerEvent) {
    const box = svg.current!.getBoundingClientRect(), k = view.width / box.width
    const x = (e.clientX - box.left) * k, y = (e.clientY - box.top) * k
    const g = cross.current!
    g.style.opacity = e.pointerType === 'mouse' ? '1' : '0'
    g.children[0].setAttribute('d', `M0 ${y}H${view.width}M${x} 0V${view.height}`)
    g.children[1].setAttribute('x', String(Math.min(x + 10, view.width - 190)))
    g.children[1].setAttribute('y', String(Math.max(y - 10, 14)))
    g.children[1].textContent = coordinates(view.projection.invert!([x, y])!)
  }

  const tip = hover === undefined ? undefined : towns.find(p => p.id === hover)
  const line = live ? 'animate-draw' : 'opacity-0'
  return (
    <div className="relative">
      <svg ref={svg} id="region-map" viewBox={`0 0 ${view.width} ${view.height}`} className="block w-full" role="group" aria-label="Map of Saarland and Luxembourg with the number of jobs per town"
           onPointerMove={follow} onPointerLeave={() => { cross.current!.style.opacity = '0' }}>
        <defs>
          <radialGradient id="edge" cx={wide ? '66%' : '50%'} cy="50%" r={wide ? '52%' : '68%'}><stop offset="55%" stopColor="#fff" /><stop offset="100%" stopColor="#000" /></radialGradient>
          <mask id="fade"><rect width={view.width} height={view.height} fill="url(#edge)" /></mask>
          <radialGradient id="glow"><stop offset="0%" stopColor="#ffb84d" stopOpacity=".7" /><stop offset="100%" stopColor="#ffb84d" stopOpacity="0" /></radialGradient>
        </defs>
        <g mask="url(#fade)">
          <path d={view.graticule} className={`fill-none stroke-[#ffffff12] ${live ? 'animate-rise' : 'opacity-0'}`} strokeWidth={.6} />
          {view.areas.map((a, i) => (
            <path key={i} d={a.d} pathLength={1} strokeDasharray={1} strokeWidth={a.near ? 1 : .6} style={{ animationDelay: `${a.near ? 100 + i % 18 * 35 : 300}ms` }}
                  className={`${line} ${a.near ? 'fill-[#1a2028] stroke-[#5b6775]' : 'fill-[#0d1014] stroke-[#232931]'}`} />))}
          {NEIGHBOURS.map(([t, lon, lat]) => label(t, lon, lat, 'fill-[#56606d] text-[11px] tracking-[.25em]'))}
        </g>
        {terrain.map((d, i) => <path key={i} d={d} className="fill-market stroke-market-text" fillOpacity={.04 + i * .013} strokeOpacity={.25 + i * .075} strokeWidth={.8} />)}
        {COUNTRY_LABELS.map(([t, lon, lat]) => label(t, lon, lat, `fill-ink opacity-75 ${wide ? 'text-[17px] tracking-[.35em]' : 'text-[12px] tracking-[.25em]'}`))}
        <g ref={cross} className="pointer-events-none opacity-0 transition-opacity"><path className="stroke-[#ffffff2e]" strokeWidth={.7} strokeDasharray="3 4" /><text className="fill-muted font-mono text-[11px]" /></g>
        {towns.map(p => {
          const r = radius(p.id), city = now.get(p.id)
          if (!r || !city) return r ? <circle key={p.id} cx={p.x} cy={p.y} r={r} className="fill-market-text" opacity={.5} /> : null
          return (
            <g key={p.id} tabIndex={0} role="button" aria-label={`${p.name}: ${plural(city.jobs, 'job')}. Open in deep dive`} className="cursor-pointer outline-none"
               onPointerEnter={() => setHover(p.id)} onPointerLeave={() => setHover(undefined)} onFocus={() => setHover(p.id)} onBlur={() => setHover(undefined)}
               onClick={() => onCity(p.id)} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onCity(p.id) } }}>
              {age === 0 && inView && city.ages[0] < NEW_DAYS && <circle cx={p.x} cy={p.y} r={r + 3} className="origin-center animate-ping-town fill-none stroke-market-text [transform-box:fill-box]" strokeWidth={1} style={{ animationDelay: `${p.id % 7 * 400}ms` }} />}
              <circle cx={p.x} cy={p.y} r={r * 2.8} fill="url(#glow)" />
              <circle cx={p.x} cy={p.y} r={r} className="fill-market-text stroke-page" strokeWidth={1.5} />
              {hover === p.id && <path d={brackets(p.x, p.y, r + 7)} className="fill-none stroke-ink" strokeWidth={1.2} />}
              <circle cx={p.x} cy={p.y} r={Math.max(14, r)} fill="transparent" />
            </g>)
        })}
        {live && named.map(p => (
          <text key={p.id} x={p.x + radius(p.id) + 8} y={p.y + 4} className="pointer-events-none fill-ink stroke-page font-mono text-[12px] [paint-order:stroke]" strokeWidth={4}>
            {p.name} <tspan className="fill-market-text">{target.get(p.id)}</tspan></text>))}
      </svg>
      {tip && now.get(tip.id) && (
        <div className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full border border-[#4a5462] bg-surface-2 px-3 py-2 text-xs"
             style={{ left: `${Math.min(88, Math.max(12, 100 * tip.x / view.width))}%`, top: `calc(${100 * tip.y / view.height}% - 22px)` }}>
          <b className="font-mono font-medium">{tip.name}</b><br /><span className="text-muted">{plural(tip.jobs, 'job')} at {tip.companies === 1 ? '1 company' : `${tip.companies} companies`}</span>
          {tip.ages[0] < NEW_DAYS && <><br /><span className="text-market-text">{tip.ages.filter(a => a < NEW_DAYS).length} new this week</span></>}
        </div>)}
    </div>
  )
}

const brackets = (x: number, y: number, r: number) => [[-1, -1], [1, -1], [1, 1], [-1, 1]]
  .map(([a, b]) => `M${x + a * r} ${y + b * (r - 5)}V${y + b * r}H${x + a * (r - 5)}`).join('')
