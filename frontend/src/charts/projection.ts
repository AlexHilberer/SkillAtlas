import { geoMercator } from 'd3-geo'
import type { MultiPoint } from 'geojson'

/** The region that has to be visible: from the Our and Eifel to the French border. */
const FRAME: MultiPoint = { type: 'MultiPoint', coordinates: [[5.74, 49.12], [7.41, 49.12], [7.41, 50.16], [5.74, 50.16]] }
/** Where the intro lands. */
export const CENTER: [number, number] = [6.575, 49.64]

export function mapView(wide: boolean) {
  const [width, height] = wide ? [1400, 780] : [520, 560]
  return { width, height, projection: geoMercator().fitExtent(wide ? [[560, 40], [1330, 740]] : [[16, 20], [504, 540]], FRAME) }
}

export const coordinates = ([lon, lat]: [number, number]) =>
  `${Math.abs(lat).toFixed(3)}° ${lat < 0 ? 'S' : 'N'}  ${Math.abs(lon).toFixed(3)}° ${lon < 0 ? 'W' : 'E'}`
