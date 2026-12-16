import { geoGraticule, geoInterpolate, geoOrthographic, geoPath } from 'd3-geo'
import type { Feature, FeatureCollection } from 'geojson'
import { useEffect, useRef } from 'react'
import region from '../geo/region.json'
import { C, FONT } from './theme'
import { CENTER, coordinates, mapView } from './projection'

const START: [number, number] = [-38, 22]
const WAIT_MS = 1100, ZOOM_MS = 5000, LAND_MS = 1100, GIVE_UP_MS = 8000
const EARTH_KM = 6371
const CITIES: [string, number, number][] = [['LONDON', -.13, 51.51], ['PARIS', 2.35, 48.86], ['BERLIN', 13.4, 52.52], ['MADRID', -3.7, 40.42], ['ROME', 12.5, 41.9],
  ['BRUSSELS', 4.35, 50.85], ['FRANKFURT', 8.68, 50.11], ['STRASBOURG', 7.75, 48.57], ['COLOGNE', 6.96, 50.94], ['METZ', 6.18, 49.12]]
const part = (home: boolean) => ({ type: 'FeatureCollection', features: (region as unknown as FeatureCollection).features.filter(f => (f.properties!.group !== 'neighbour') === home) }) as FeatureCollection
// The golden ratio spreads the stars evenly without a random source.
const STARS = Array.from({ length: 420 }, (_, i) => ({ x: i * .61803 % 1, y: i * .75488 % 1, size: .5 + i % 7 / 5, depth: .3 + i % 5 / 6 }))
const ROUTES = CITIES.map(([, lon, lat]) => geoInterpolate([lon, lat], CENTER))
const HOME = part(true), NEIGHBOURS = part(false)

const ease = (t: number) => t < .5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2
const between = (value: number, from: number, to: number) => Math.min(1, Math.max(0, (value - from) / (to - from)))

/** Flies from space to the region and lands exactly on the map below. The globe turns until that map is there. */
export function Intro({ onLand, onDone }: { onLand: () => void; onDone: () => void }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const calls = useRef({ onLand, onDone })
  useEffect(() => { calls.current = { onLand, onDone } })
  useEffect(() => {
    const c = canvas.current!, g = c.getContext('2d')!
    let world: (Feature & { properties: { europe: boolean } })[] = [], frame = 0, begin = 0, landed = false
    const opened = performance.now()
    const skip = () => { calls.current.onLand(); calls.current.onDone() }
    const key = (e: KeyboardEvent) => { e.preventDefault(); skip() }
    void import('../geo/world.json').then(m => { world = (m.default as unknown as FeatureCollection).features as typeof world }).catch(skip)

    function draw(now: number) {
      const ratio = Math.min(2, devicePixelRatio), w = innerWidth, h = innerHeight
      if (c.width !== Math.round(w * ratio) || c.height !== Math.round(h * ratio)) { c.width = Math.round(w * ratio); c.height = Math.round(h * ratio) }
      const map = document.getElementById('region-map')?.getBoundingClientRect()
      if (!begin && map?.width && world.length && now - opened > WAIT_MS) begin = now
      if (!begin && now - opened > GIVE_UP_MS) return skip()
      const raw = begin ? Math.min(1, (now - begin) / ZOOM_MS) : 0, t = ease(raw)

      const far = Math.min(w, h) * .4
      let scale = far, x = w / 2, y = h / 2
      if (map?.width) {
        const view = mapView(matchMedia('(min-width: 768px)').matches), k = map.width / view.width
        const [cx, cy] = view.projection(CENTER)!
        const near = view.projection.scale() * k / Math.cos(CENTER[1] * Math.PI / 180)
        scale = far * (near / far) ** t
        const move = between(t, .15, 1)
        x += (map.left + cx * k - x) * move
        y += (map.top + cy * k - y) * move
      }
      const turn = ease(between(raw, 0, .62)), drift = (now - opened) / 260 * (1 - turn)
      const centre: [number, number] = [START[0] + drift + (CENTER[0] - START[0] - drift) * turn, START[1] + (CENTER[1] - START[1]) * turn]
      const projection = geoOrthographic().rotate([-centre[0], -centre[1]]).scale(scale).translate([x, y]).clipExtent([[-20, -20], [w + 20, h + 20]]).precision(.4)
      const path = geoPath(projection, g), zoom = scale / far

      g.setTransform(ratio, 0, 0, ratio, 0, 0)
      g.globalAlpha = 1
      g.fillStyle = C.page
      g.fillRect(0, 0, w, h)
      const space = 1 - between(zoom, 1.6, 7)
      if (space) {
        g.fillStyle = C.ink
        for (const s of STARS) {
          const sx = ((s.x - centre[0] / 360 * s.depth) % 1 + 1) % 1 * w - w / 2, sy = s.y * h - h / 2, spread = 1 + (zoom - 1) * s.depth * .5
          g.globalAlpha = space * s.depth * (.55 + .45 * Math.sin(now / 600 + s.x * 40))
          g.fillRect(w / 2 + sx * spread, h / 2 + sy * spread, s.size, s.size)
        }
        g.globalAlpha = 1
      }
      if (zoom < 9) {
        const halo = g.createRadialGradient(x, y, scale * .96, x, y, scale * 1.22)
        halo.addColorStop(0, '#3b9fe04d'); halo.addColorStop(1, '#3b9fe000')
        g.globalAlpha = 1 - between(zoom, 2, 9)
        g.fillStyle = halo
        g.fillRect(0, 0, w, h)
        g.globalAlpha = 1
      }
      const stroke = (shape: Parameters<typeof path>[0], colour: string, width: number, fill?: string) => {
        g.beginPath(); path(shape)
        if (fill) { g.fillStyle = fill; g.fill() }
        g.strokeStyle = colour; g.lineWidth = width; g.stroke()
      }
      stroke({ type: 'Sphere' }, '#3a4552', 1, '#0b0e12')
      const grid = zoom < 6 ? 10 : zoom < 40 ? 2 : .5
      const around = 70 / zoom + 3
      stroke(geoGraticule().extentMajor([[-180, -80], [180, 80]]).step([grid, grid]).extent(zoom < 6 ? [[-180, -80], [180, 80.01]]
        : [[centre[0] - around, centre[1] - around], [centre[0] + around, centre[1] + around]]).precision(2)(), '#ffffff12', .6)
      const visible = zoom < 3.5 ? world : world.filter(f => f.properties.europe)
      g.beginPath()
      visible.forEach(f => path(f))
      g.fillStyle = '#171c23'; g.fill()
      g.strokeStyle = zoom < 2 ? '#56616e' : '#6d7987'; g.lineWidth = .8
      const close = between(zoom, 9, 22)  // the coarse borders give way to the detailed ones
      g.globalAlpha = 1 - close
      g.stroke()
      if (close) {
        const [cx, cy] = projection(CENTER)!, [[left], [right]] = path.bounds(NEIGHBOURS)
        const fade = g.createRadialGradient(cx, cy, 0, cx, cy, (right - left) * .46)
        fade.addColorStop(.5, '#3a4552'); fade.addColorStop(1, '#3a455200')
        g.globalAlpha = close
        g.beginPath(); path(NEIGHBOURS); g.strokeStyle = fade; g.stroke()
      }

      g.globalAlpha = .35 + .65 * between(zoom, 1, 6)
      stroke(HOME, C.marketText, 1 + between(zoom, 2, 20), '#d98a1f55')
      g.globalAlpha = 1

      ROUTES.forEach((route, i) => {
        const head = ease(between(raw, .22 + i * .018, .62 + i * .018)), tail = ease(between(raw, .4 + i * .018, .82))
        if (!head || tail === 1) return
        g.globalAlpha = .75
        stroke({ type: 'LineString', coordinates: Array.from({ length: 13 }, (_, n) => route(tail + (head - tail) * n / 12)) }, C.marketText, 1.2)
        const tip = projection(route(head))
        if (tip && head < 1) { g.fillStyle = '#fff'; g.beginPath(); g.arc(tip[0], tip[1], 2.2, 0, 7); g.fill() }
      })
      const target = projection(CENTER)!
      const ring = (radius: number, alpha: number, width: number) => {
        g.globalAlpha = Math.max(0, alpha); g.strokeStyle = C.marketText; g.lineWidth = width
        g.beginPath(); g.arc(target[0], target[1], radius, 0, 7); g.stroke()
      }
      const aim = between(raw, .04, .2) * (1 - between(raw, .6, .8))
      if (aim) for (const offset of [0, .5]) { const p = (now / 1500 + offset) % 1; ring(12 + p * 110, aim * (1 - p) * .7, 1.2) }

      g.font = `500 11px ${FONT}`
      for (const [name, lon, lat] of CITIES) {
        const at = projection([lon, lat]), alpha = between(zoom, 2.2, 4) * (1 - between(raw, .8, .95))
        if (!at || !alpha) continue
        g.globalAlpha = alpha
        g.fillStyle = C.ink; g.fillRect(at[0] - 1.5, at[1] - 1.5, 3, 3)
        g.fillStyle = C.muted; g.fillText(name, at[0] + 8, at[1] + 4)
      }
      const [[x0, y0], [x1, y1]] = path.bounds(HOME)
      const lock = between(raw, .02, .3), gap = 14 + 260 * (1 - ease(lock)), arm = 16
      g.globalAlpha = lock * (1 - between(raw, .92, 1))
      g.strokeStyle = C.marketText; g.lineWidth = 1.5
      g.beginPath()
      for (const [cx, cy, sx, sy] of [[x0 - gap, y0 - gap, 1, 1], [x1 + gap, y0 - gap, -1, 1], [x1 + gap, y1 + gap, -1, -1], [x0 - gap, y1 + gap, 1, -1]]) {
        g.moveTo(cx + sx * arm, cy); g.lineTo(cx, cy); g.lineTo(cx, cy + sy * arm)
      }
      g.stroke()

      g.globalAlpha = 1 - between(raw, .9, 1)
      const left = w < 700 ? 20 : 48, base = h - (w < 700 ? 40 : 56)
      g.fillStyle = C.ink; g.font = `600 ${w < 700 ? 30 : 52}px ${FONT}`
      g.fillText('SKILLATLAS'.slice(0, Math.ceil(between(now - opened, 80, 620) * 10)), left, base - 44)
      g.font = `400 12px ${FONT}`; g.fillStyle = C.muted
      g.fillText(coordinates(centre), left, base - 16)
      g.fillText(`View ${Math.round(Math.min(2 * EARTH_KM, w / scale * EARTH_KM)).toLocaleString('en')} km wide`, left, base + 4)

      if (raw === 1 && !landed) { landed = true; calls.current.onLand() }
      if (landed) {
        const fade = between(now - begin - ZOOM_MS, 0, LAND_MS)
        for (const delay of [0, .12, .24]) { const p = between(fade, delay, 1); if (p) ring(1 + (1 - (1 - p) ** 3) * Math.hypot(w, h) * .6, 1 - p, 3 - delay * 8) }
        c.style.opacity = String(1 - fade)
        if (fade === 1) return calls.current.onDone()
      }
      frame = requestAnimationFrame(draw)
    }
    frame = requestAnimationFrame(draw)
    document.body.style.overflow = 'hidden'
    scrollTo(0, 0)
    addEventListener('keydown', key)
    return () => { cancelAnimationFrame(frame); document.body.style.overflow = ''; removeEventListener('keydown', key) }
  }, [])
  return (
    <div className="fixed inset-0 z-50" onClick={() => { onLand(); onDone() }} role="img" aria-label="Zoom from the globe to Saarland and Luxembourg">
      <canvas ref={canvas} className="h-full w-full" />
      <span className="absolute bottom-6 right-6 font-mono text-[11px] text-muted">Click or press a key to skip</span>
    </div>
  )
}
