import { contourDensity } from 'd3-contour'
import { geoGraticule, geoMercator, geoPath } from 'd3-geo'
import type { Feature, FeatureCollection, MultiPoint, MultiPolygon } from 'geojson'
import { useMemo, useState } from 'react'
import type { CityJobs } from '../api'
import { plural } from '../format'
import region from '../geo/region.json'
import { useMedia } from '../useMedia'

type Area = Feature & { properties: { name: string; group: 'saarland' | 'luxembourg' | 'neighbour' } }
const AREAS = (region as unknown as FeatureCollection).features as Area[]
const LEVELS = [.006, .016, .036, .075, .14, .24, .38, .56, .78]
/** The region that has to be visible: from the Our and Eifel to the French border. */
const FRAME: MultiPoint = { type: 'MultiPoint', coordinates: [[5.74, 49.12], [7.41, 49.12], [7.41, 50.16], [5.74, 50.16]] }
const COUNTRY_LABELS: [string, number, number][] = [['Luxembourg', 6.05, 49.93], ['Saarland', 6.98, 49.5]]
const NEIGHBOURS: [string, number, number][] = [['France', 6.45, 49.2], ['Belgium', 5.6, 49.85], ['Rhineland-Palatinate', 6.95, 49.95]]

/** Job density drawn as terrain: every contour line joins places with the same number of jobs nearby. */
export function RegionMap({ cities, onCity }: { cities: CityJobs[]; onCity: (id: number) => void }) {
  const wide = useMedia('(min-width: 768px)')
  const [hover, setHover] = useState<CityJobs>()
  const [W, H] = wide ? [1400, 780] : [520, 560]
  const map = useMemo(() => {
    const projection = geoMercator().fitExtent(wide ? [[560, 40], [1330, 740]] : [[16, 20], [504, 540]], FRAME)
    const path = geoPath(projection)
    const points = cities.map(c => { const [x, y] = projection([c.lon, c.lat])!; return { ...c, x, y } })
    const density = contourDensity<typeof points[number]>().x(p => p.x).y(p => p.y).weight(p => p.jobs).size([W, H]).bandwidth(wide ? 30 : 20).cellSize(4)
    const at = (density as unknown as { contours: (p: typeof points) => ((level: number) => MultiPolygon) & { max: number } }).contours(points) // missing in the types
    const draw = geoPath()
    return {
      path, points, project: projection,
      terrain: points.length ? LEVELS.map(l => draw(at(at.max * l)) ?? '') : [],
      graticule: path(geoGraticule().extent([[5, 48.5], [8.5, 51]]).step([.5, .5]).precision(.1)()) ?? '',
    }
  }, [cities, wide, W, H])
  const most = Math.max(...cities.map(c => c.jobs), 1)
  const radius = (jobs: number) => 2.5 + (wide ? 11 : 8) * Math.sqrt(jobs / most)
  const named = map.points.filter((p, i) => i < (wide ? 7 : 4)
    && !map.points.slice(0, i).some(q => Math.abs(q.y - p.y) < 20 && Math.abs(q.x - p.x) < 110))
  const label = (text: string, lon: number, lat: number, className: string) => {
    const [x, y] = map.project([lon, lat])!
    return <text key={text} x={x} y={y} textAnchor="middle" className={className}>{text}</text>
  }
  const tip = hover && map.points.find(p => p.id === hover.id)
  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="block w-full" role="group" aria-label="Map of Saarland and Luxembourg with the number of jobs per town">
        <defs>
          <radialGradient id="edge" cx={wide ? '66%' : '50%'} cy="50%" r={wide ? '50%' : '68%'}><stop offset="58%" stopColor="#fff" /><stop offset="100%" stopColor="#000" /></radialGradient>
          <mask id="fade"><rect width={W} height={H} fill="url(#edge)" /></mask>
          <radialGradient id="glow"><stop offset="0%" stopColor="#f4b860" stopOpacity=".75" /><stop offset="100%" stopColor="#f4b860" stopOpacity="0" /></radialGradient>
        </defs>
        <g mask="url(#fade)">
          {AREAS.map((a, i) => (
            <path key={i} d={map.path(a) ?? ''} strokeWidth={a.properties.group === 'neighbour' ? .5 : .9}
                  className={a.properties.group === 'neighbour' ? 'fill-[#0a171e] stroke-[#16272f]' : 'fill-[#132830] stroke-[#36545d]'} />))}
          <path d={map.graticule} className="fill-none stroke-[#ffffff10]" strokeDasharray="1 5" />
          {NEIGHBOURS.map(([t, lon, lat]) => label(t, lon, lat, 'fill-[#5d7377] font-display text-[17px] italic'))}
        </g>
        {map.terrain.map((d, i) => (
          <path key={i} d={d} className="animate-rise fill-market stroke-market-text" style={{ animationDelay: `${150 + i * 70}ms` }}
                fillOpacity={.035 + i * .012} strokeOpacity={.22 + i * .07} strokeWidth={.8} />))}
        {COUNTRY_LABELS.map(([t, lon, lat]) => label(t, lon, lat, `fill-ink font-display ${wide ? 'text-[30px]' : 'text-[22px]'} italic opacity-70`))}
        {map.points.map(p => (
          <g key={p.id} tabIndex={0} role="button" aria-label={`${p.name}: ${plural(p.jobs, 'job')}. Open in deep dive`} className="cursor-pointer outline-none"
             onPointerEnter={() => setHover(p)} onPointerLeave={() => setHover(undefined)} onFocus={() => setHover(p)} onBlur={() => setHover(undefined)}
             onClick={() => onCity(p.id)} onKeyDown={e => e.key === 'Enter' && onCity(p.id)}>
            <circle cx={p.x} cy={p.y} r={radius(p.jobs) * 2.8} fill="url(#glow)" />
            <circle cx={p.x} cy={p.y} r={radius(p.jobs)} className="fill-market-text stroke-page" strokeWidth={hover?.id === p.id ? 0 : 1.5} />
            {hover?.id === p.id && <circle cx={p.x} cy={p.y} r={radius(p.jobs) + 5} className="fill-none stroke-ink" />}
            <circle cx={p.x} cy={p.y} r={Math.max(14, radius(p.jobs))} fill="transparent" />
          </g>))}
        {named.map(p => (
          <text key={p.id} x={p.x + radius(p.jobs) + 7} y={p.y + 4} className="pointer-events-none fill-ink stroke-page text-[13px] font-medium [paint-order:stroke]" strokeWidth={3}>
            {p.name} <tspan className="fill-market-text">{p.jobs}</tspan></text>))}
      </svg>
      {tip && (
        <div className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full rounded-xl border border-[#36515a] bg-surface-2 px-3 py-2 text-xs shadow-xl"
             style={{ left: `${Math.min(88, Math.max(12, 100 * tip.x / W))}%`, top: `calc(${100 * tip.y / H}% - 18px)` }}>
          <b>{tip.name}</b><br /><span className="text-muted">{plural(tip.jobs, 'job')} at {tip.companies === 1 ? '1 company' : `${tip.companies} companies`}</span>
        </div>)}
    </div>
  )
}
