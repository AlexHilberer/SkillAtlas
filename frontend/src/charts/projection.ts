import { geoMercator } from 'd3-geo'
import type { MultiPoint } from 'geojson'

/** The region that has to be visible: Luxembourg, Saarland and the Trier region. Towns a little beyond it still show, see `ON_MAP` in api/overview.py. */
const [WEST, SOUTH, EAST, NORTH] = [5.73, 49.1, 7.42, 50.2]
const FRAME: MultiPoint = { type: 'MultiPoint', coordinates: [[WEST, SOUTH], [EAST, SOUTH], [EAST, NORTH], [WEST, NORTH]] }
/** Where the drawn borders end, see build_geo.py. */
const DATA = [4, 48.2, 9.4, 51.1]
/** Where the intro lands. */
export const CENTER: [number, number] = [6.6, 49.65]
const CONTENT = 1600

/** Places the region in a map of this many pixels. Beside the headline on wide screens, below it on small ones. */
export function mapView(width: number, height: number) {
  const wide = width >= 768, content = Math.min(width, CONTENT), left = (width - content) / 2
  const projection = geoMercator().fitExtent(wide ? [[left + content * .4, 44], [left + content * .95, height - 44]] : [[14, 22], [width - 14, height - 22]], FRAME)
  const [x0, y0] = projection([WEST, NORTH])!, [x1, y1] = projection([EAST, SOUTH])!
  const [dataLeft, dataTop] = projection([DATA[0], DATA[3]])!, [dataRight, dataBottom] = projection([DATA[2], DATA[1]])!
  /** Along each axis: invisible, fully visible, fully visible, invisible. Reaches zero before the window or the data ends. */
  const fade = {
    x: [Math.max(0, dataLeft), x0 + (x1 - x0) * .06, x1 - (x1 - x0) * .06, Math.min(width, dataRight)],
    y: [Math.max(0, dataTop), y0 + (y1 - y0) * .06, y1 - (y1 - y0) * .06, Math.min(height, dataBottom)],
  }
  return { width, height, wide, projection, fade }
}

export const coordinates = ([lon, lat]: [number, number]) =>
  `${Math.abs(lat).toFixed(3)}° ${lat < 0 ? 'S' : 'N'}  ${Math.abs(lon).toFixed(3)}° ${lon < 0 ? 'W' : 'E'}`
