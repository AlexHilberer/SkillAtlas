import { contourDensity } from 'd3-contour'
import { geoPath } from 'd3-geo'
import type { MultiPolygon } from 'geojson'
import { useEffect, useMemo, useRef, useState } from 'react'
import { reducedMotion } from './theme'

export type Town = { id: number; x: number; y: number }
const LEVELS = [.006, .016, .036, .075, .14, .24, .38, .56, .78]
const EASE_MS = 260

type Contours = ((level: number) => MultiPolygon) & { max: number }
const draw = geoPath()

/** Numbers that glide to their new value. Everything that moves on the map comes from here. */
export function useGlide(target: Map<number, number>): Map<number, number> {
  const [shown, setShown] = useState<Map<number, number>>(new Map())
  const current = useRef(shown)
  useEffect(() => {
    if (reducedMotion()) { current.current = target; setShown(target); return }
    let frame = 0, last = performance.now()
    const tick = (now: number) => {
      const step = 1 - Math.exp(-Math.min(now - last, 60) / EASE_MS)
      last = now
      const next = new Map<number, number>()
      let moving = false
      for (const id of new Set([...current.current.keys(), ...target.keys()])) {
        const goal = target.get(id) ?? 0, from = current.current.get(id) ?? 0
        const near = Math.abs(goal - from) < .02
        if (!near) moving = true
        if (!near || goal) next.set(id, near ? goal : from + (goal - from) * step)
      }
      current.current = next
      setShown(next)
      if (moving) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [target])
  return shown
}

/** Job density as contour lines. `peak` is the highest density of the complete data, so that a shorter span looks lower. */
export function useTerrain(towns: Town[], jobs: Map<number, number>, all: Map<number, number>, size: [number, number], bandwidth: number): string[] {
  const [width, height] = size
  const contours = useMemo(() => {
    const density = contourDensity<Town & { jobs: number }>().x(p => p.x).y(p => p.y).weight(p => p.jobs).size([width, height]).bandwidth(bandwidth).cellSize(8)
    return (values: Map<number, number>) => {
      const points = towns.filter(t => values.get(t.id)).map(t => ({ ...t, jobs: values.get(t.id)! }))
      return (density as unknown as { contours: (p: typeof points) => Contours }).contours(points) // missing in the types
    }
  }, [towns, width, height, bandwidth])
  const peak = useMemo(() => contours(all).max, [contours, all])
  return useMemo(() => {
    if (!peak || !jobs.size) return []
    const at = contours(jobs)
    return LEVELS.map(level => draw(at(peak * level)) ?? '')
  }, [contours, jobs, peak])
}
