"""Creates the map and the town coordinates. Run once, the results are committed. Needs internet and shapely.
  python taxonomy/build_geo.py
Sources: GISCO, (c) EuroGraphics for the administrative boundaries; GeoNames, CC BY 4.0."""
import csv
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

from shapely.geometry import MultiPolygon, box, mapping, shape
from shapely.geometry.polygon import orient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from app.taxonomy import place_key  # noqa: E402

WEST, SOUTH, EAST, NORTH = 5.3, 48.9, 7.9, 50.4
NUTS = 'https://gisco-services.ec.europa.eu/distribution/v2/nuts/geojson/NUTS_RG_01M_2024_4326_LEVL_3.geojson'
CANTONS = 'https://www.geoboundaries.org/api/current/gbOpen/LUX/ADM1/'
WORLD = 'https://gisco-services.ec.europa.eu/distribution/v2/countries/geojson/CNTR_RG_{}_2020_4326.geojson'
GEONAMES = 'https://download.geonames.org/export/dump/{}.zip'
COUNTRIES = {'DE': 'Germany', 'LU': 'Luxembourg', 'FR': 'France', 'BE': 'Belgium'}


def get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={'User-Agent': 'map-builder'})
    with urllib.request.urlopen(request, timeout=300) as r:
        return r.read()


def rounded(value):
    return [rounded(v) for v in value] if isinstance(value, (list, tuple)) else round(value, 4)


def feature(name: str, group: str, geometry) -> dict:
    geometry = geometry.intersection(box(WEST, SOUTH, EAST, NORTH)).simplify(0.0015)
    geometry = mapping(geometry)
    return {'type': 'Feature', 'properties': {'name': name, 'group': group},
            'geometry': {'type': geometry['type'], 'coordinates': rounded(geometry['coordinates'])}}


def build_map() -> None:
    features = []
    for f in json.loads(get(NUTS))['features']:
        p, geometry = f['properties'], shape(f['geometry'])
        if p['NUTS_ID'].startswith('LU') or not geometry.intersects(box(WEST, SOUTH, EAST, NORTH)):
            continue
        features.append(feature(p['NUTS_NAME'], 'saarland' if p['NUTS_ID'].startswith('DEC') else 'neighbour', geometry))
    cantons = json.loads(get(json.loads(get(CANTONS))['gjDownloadURL']))
    features += [feature(f['properties']['shapeName'], 'luxembourg', shape(f['geometry'])) for f in cantons['features']]
    target = ROOT / 'frontend' / 'src' / 'geo' / 'region.json'
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps({'type': 'FeatureCollection', 'features': features}, ensure_ascii=False, separators=(',', ':')))


def build_world() -> None:
    """Country borders for the zoom at the start: coarse worldwide, finer in Europe."""
    europe = box(-25, 34, 45, 72)
    features = []
    for resolution, inside, tolerance in (('60M', False, 0.25), ('20M', True, 0.03)):
        for f in json.loads(get(WORLD.format(resolution)))['features']:
            geometry = shape(f['geometry']).buffer(0)
            if geometry.representative_point().within(europe) != inside:
                continue
            parts = getattr(geometry.simplify(tolerance), 'geoms', None) or [geometry.simplify(tolerance)]
            # d3 expects clockwise outlines, otherwise it fills the rest of the globe.
            kept = [orient(g, -1.0) for g in parts if g.geom_type == 'Polygon' and g.area > (0.02 if inside else 1)]
            if kept:
                coordinates = mapping(MultiPolygon(kept))['coordinates']
                features.append({'type': 'Feature', 'properties': {'europe': inside}, 'geometry': {
                    'type': 'MultiPolygon', 'coordinates': [[[[round(x, 2), round(y, 2)] for x, y in ring] for ring in polygon] for polygon in coordinates]}})
    target = ROOT / 'frontend' / 'src' / 'geo' / 'world.json'
    target.write_text(json.dumps({'type': 'FeatureCollection', 'features': features}, separators=(',', ':')))


def build_places() -> None:
    best: dict[tuple[str, str], tuple] = {}
    for code, country in COUNTRIES.items():
        with zipfile.ZipFile(io.BytesIO(get(GEONAMES.format(code)))) as z:
            for line in z.read(f'{code}.txt').decode().splitlines():
                c = line.split('\t')
                lat, lon, population = float(c[4]), float(c[5]), int(c[14] or 0)
                if c[6] != 'P' or not (SOUTH < lat < NORTH and WEST < lon < EAST):
                    continue
                names = {c[1], c[2]} | (set(c[3].split(',')) if country == 'Luxembourg' or population > 5000 else set())
                for name in names:
                    key = place_key(name)
                    if not key.isascii() and any(ord(ch) > 0x24F for ch in key):
                        continue
                    rank = (name == c[1], population)  # a town's own name beats another town's alternative name
                    if key and rank > best.get((key, country), ((False, -1),))[0]:
                        best[key, country] = (rank, lat, lon)
    with (ROOT / 'taxonomy' / 'places.csv').open('w', encoding='utf-8', newline='') as f:
        out = csv.writer(f, lineterminator='\n')
        out.writerow(['key', 'country', 'lat', 'lon'])
        out.writerows((key, country, round(lat, 4), round(lon, 4)) for (key, country), (_, lat, lon) in sorted(best.items()))


if __name__ == '__main__':
    build_places()
    build_map()
    build_world()
