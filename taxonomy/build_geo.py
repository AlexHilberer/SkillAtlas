"""Creates the map and the town coordinates. Run once, the results are committed. Needs internet and shapely.
  python taxonomy/build_geo.py
Sources and licences are listed in NOTICE. Keep it current when a source changes."""
import csv
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

from shapely.geometry import MultiPolygon, box, mapping, shape
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from app.taxonomy import place_key  # noqa: E402

TOWNS = (5.3, 48.9, 8.6, 50.6)
MAP = (4.0, 48.2, 9.4, 51.1)
GERMANY = ('https://sgx.geodatenzentrum.de/wfs_vg250?service=WFS&version=2.0.0&request=GetFeature&typeNames=vg250_krs'
           '&outputFormat=application/json&srsName=EPSG:4326')
FRANCE = ('https://data.geopf.fr/wfs/ows?service=WFS&version=2.0.0&request=GetFeature&typeNames=ADMINEXPRESS-COG-CARTO.LATEST:departement'
          '&outputFormat=application/json&srsName=EPSG:4326&bbox={},EPSG:4326'.format(','.join(map(str, MAP))))
LUXEMBOURG = ('https://download.data.public.lu/resources/limites-administratives-du-grand-duche-de-luxembourg/20231123-101528/'
              'communes4326.geojson')
NATURAL_EARTH = 'https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_{}.geojson'
GEONAMES = 'https://download.geonames.org/export/dump/{}.zip'
COUNTRIES = {'DE': 'Germany', 'LU': 'Luxembourg', 'FR': 'France', 'BE': 'Belgium'}
SAARLAND = {'Regionalverband Saarbrücken', 'Merzig-Wadern', 'Neunkirchen', 'Saarlouis', 'Saarpfalz-Kreis', 'St. Wendel'}
PALATINATE = {'Trier', 'Trier-Saarburg', 'Eifelkreis Bitburg-Prüm', 'Vulkaneifel', 'Bernkastel-Wittlich', 'Birkenfeld', 'Kusel',
              'Kaiserslautern', 'Donnersbergkreis', 'Pirmasens', 'Zweibrücken', 'Südwestpfalz', 'Landau in der Pfalz', 'Südliche Weinstraße',
              'Neustadt an der Weinstraße', 'Bad Dürkheim', 'Germersheim', 'Koblenz', 'Mayen-Koblenz', 'Neuwied', 'Rhein-Lahn-Kreis',
              'Cochem-Zell', 'Rhein-Hunsrück-Kreis'}


def get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={'User-Agent': 'map-builder'})
    with urllib.request.urlopen(request, timeout=300) as r:
        return r.read()


def rounded(value):
    return [rounded(v) for v in value] if isinstance(value, (list, tuple)) else round(value, 4)


def features_of(url: str) -> list[dict]:
    return json.loads(get(url))['features']


def feature(name: str, group: str, geometry) -> dict:
    geometry = geometry.intersection(box(*MAP)).simplify(0.004 if group == 'neighbour' else 0.0015)
    geometry = mapping(geometry)
    return {'type': 'Feature', 'properties': {'name': name, 'group': group},
            'geometry': {'type': geometry['type'], 'coordinates': rounded(geometry['coordinates'])}}


def build_map() -> None:
    areas = [(f['properties']['nom_officiel'], 'neighbour', shape(f['geometry'])) for f in features_of(FRANCE)]
    areas += [(f['properties']['name'], 'neighbour', shape(f['geometry']))
              for f in features_of(NATURAL_EARTH.format('10m_admin_1_states_provinces')) if f['properties']['adm0_a3'] == 'BEL']
    found = set()
    for f in features_of(GERMANY):
        name = f['properties']['gen']
        group = 'saarland' if name in SAARLAND else 'palatinate' if name in PALATINATE else 'neighbour'
        areas.append((name, group, shape(f['geometry'])))
        found.add(name)
    if missing := (SAARLAND | PALATINATE) - found:
        raise SystemExit(f'districts not found: {missing}')
    cantons: dict[str, list] = {}
    for f in features_of(LUXEMBOURG):
        cantons.setdefault(f['properties']['CANTON'], []).append(shape(f['geometry']).buffer(0.0003))  # closes the seams
    areas += [(name, 'luxembourg', unary_union(communes).buffer(-0.0003)) for name, communes in cantons.items()]
    visible = [feature(name, group, g.buffer(0)) for name, group, g in areas if g.intersects(box(*MAP))]
    visible.sort(key=lambda f: f['properties']['group'] != 'neighbour')  # the region is drawn over its neighbours
    write('region', visible)


def write(name: str, features: list[dict]) -> None:
    target = ROOT / 'frontend' / 'src' / 'geo' / f'{name}.json'
    target.write_text(json.dumps({'type': 'FeatureCollection', 'features': features}, ensure_ascii=False, separators=(',', ':')))


def build_world() -> None:
    """Country borders for the zoom at the start: coarse worldwide, finer in Europe."""
    europe = box(-25, 34, 45, 72)
    features = []
    for resolution, inside, tolerance in (('110m', False, 0.25), ('50m', True, 0.03)):
        for f in features_of(NATURAL_EARTH.format(f'{resolution}_admin_0_countries')):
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
    write('world', features)


def build_places() -> None:
    west, south, east, north = TOWNS
    best: dict[tuple[str, str], tuple] = {}
    for code, country in COUNTRIES.items():
        with zipfile.ZipFile(io.BytesIO(get(GEONAMES.format(code)))) as z:
            for line in z.read(f'{code}.txt').decode().splitlines():
                c = line.split('\t')
                lat, lon, population = float(c[4]), float(c[5]), int(c[14] or 0)
                if c[6] != 'P' or not (south < lat < north and west < lon < east):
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
