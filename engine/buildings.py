"""Walks the OSM buildings and hands each to its template.  Looks come from styles.py; landmarks.py builds the ones listed in its IDS itself.
Buildings without a look get one by OSM tag and size when config.DEFAULT_LOOKS asks for it (`guess`), so the first draft already resembles the place."""
import numpy as np
from shapely.geometry import LineString
import ground
from geo import AREA
from stylebook import looks
from panel_block import apartment, tower
from public import public, small
from looks import I, R
import district, suburban
APT, TOWER, PUB = looks(ground.osm); AREA_IN = AREA.buffer(6)
HOUSE = {'house', 'detached', 'semidetached_house', 'residential', 'bungalow', 'farm', 'villa', 'cabin', 'static_caravan'}
SHED = {'shed', 'garage', 'garages', 'carport', 'hut', 'barn', 'outbuilding', 'greenhouse'}
SHOP = {'retail', 'supermarket', 'kiosk', 'warehouse', 'industrial', 'hangar'}
CIVIC = ('amenity', 'office', 'shop', 'tourism', 'healthcare', 'craft', 'leisure', 'public_transport', 'power', 'man_made', 'military')
WALLS = ('#b8674f', '#cdbfa8', '#d8d2c4', '#a9745c', '#bfb5a6', '#c9c5bd')
def guess(i, t, p):
    """first-draft template for a building nobody has styled yet, from its OSM tags and size: (kind, look) or (None, None)"""
    d = district.opt('DEFAULT_LOOKS') or {}; b = t.get('building', 'yes'); a = p.area; civic = any(k in t for k in CIVIC)
    try: n = int(float(t.get('building:levels', 0) or 0))
    except ValueError: n = 0
    if d.get('houses') and not civic:
        if b in SHED or (b == 'yes' and a < 45): return 'shed', None
        if b == 'terrace' and a > 60: return 'terrace', None
        if b == 'apartments' and n <= 3 and 250 < a < 2200: return 'garden', None
        if (b in HOUSE and 45 <= a < 600 or b == 'yes' and 45 <= a < 360) and n <= 3: return 'house', None
    if d.get('public') and a > 110 and b not in SHED | {'roof', 'ruins', 'construction'} and 'power' not in t:
        wall = WALLS[i % len(WALLS)]
        if b in SHOP or 'shop' in t: return 'public', R(wall, max(4.8, n*3.4))
        return 'public', I(wall, n or (3 if b in ('apartments', 'office', 'hotel', 'hospital') else 1 if a < 400 else 2))
    return None, None
def build(S, skip=()):
    o = ground.osm; B = o.buildings(45); ents = o.entrances(); hgt = {i: 27 if i in APT else 36 if i in TOWER else 5 for i, _, _ in B}
    pas = [LineString(o.pts(w)) for w in o.W.values() if w.get('tags', {}).get('tunnel') == 'building_passage' and len(w['nodes']) > 1]; pas = [LineString([np.array(g.coords[0])-(np.array(g.coords[-1])-g.coords[0])*.3, np.array(g.coords[-1])+(np.array(g.coords[-1])-g.coords[0])*.3]) for g in pas]; cnt = {}
    for i, t, p in B:
        if p.geom_type != 'Polygon' or p.area < 8 or not p.intersects(ground.EXT) or i in skip: continue
        oth = [(q, hgt[k]) for k, _, q in B if k != i and q.distance(p) < 2]; k = 'apt' if i in APT else 'tower' if i in TOWER else 'public' if i in PUB else 'small'; cnt[k] = cnt.get(k, 0)+1
        if k == 'apt': apartment(S, i, t, p, ents, oth, pas, APT[i])
        elif k == 'tower': tower(S, i, t, p, TOWER[i], oth)
        elif k == 'public': public(S, i, t, p, PUB[i], oth)
        elif p.within(ground.EXT):
            g, st = guess(i, t, p); cnt[g or k] = cnt.get(g or k, 0)+1; cnt[k] -= 1
            if g == 'house': suburban.house(S, i, t, p, oth)
            elif g == 'terrace': suburban.terrace(S, i, t, p, oth)
            elif g == 'garden': suburban.garden_apartment(S, i, t, p)
            elif g == 'shed': suburban.outbuilding(S, i, t, p)
            elif g == 'public': public(S, i, t, p, st, oth)
            else: small(S, i, t, p, oth, not p.within(AREA_IN))
    print({k: v for k, v in cnt.items() if v})
