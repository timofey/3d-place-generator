"""Terrain, underpasses + bridges, roads, kerbs, paths, markings. All surfaces are the terrain triangles clipped by class polygons, so
everything drapes exactly.  H(x,y) is the single source of truth for ground height."""
import json, numpy as np, shapely, mapbox_earcut as earcut
from scipy.ndimage import gaussian_filter, map_coordinates
from shapely.geometry import Polygon, LineString, Point, MultiLineString, box
from shapely.ops import unary_union, linemerge
from PIL import Image
from geo import *
import district
_LY = district.part('layout'); LY = lambda k, d: getattr(_LY, k, d)          # district plan polygons, see districts/_template/layout.py
EXT = AREA.buffer(45, join_style=2)
STEP = 4.0; KERB = .13
X0, Y0, X1, Y1 = EXT.bounds; X0 -= STEP; Y0 -= STEP
NX, NY = int((X1-X0)/STEP)+3, int((Y1-Y0)/STEP)+3
R = json.load(open(f'{DIR}/data/rasters.json')); DEM = gaussian_filter(np.load(f'{DIR}/data/dem.npy').astype(float), 6)
osm = OSM()
def raster(a, b, x, y):
    W, S, E, N = b; h, w = a.shape[:2]; return map_coordinates(a, [(N-np.asarray(y))/(N-S)*h-.5, (np.asarray(x)-W)/(E-W)*w-.5], order=1, mode='nearest')
ZREF = district.opt('ELEVATION0')                # elevation that becomes z = 0; neighbouring districts of one city must share it
if ZREF is None: ZREF = float(raster(DEM, R['dem'], [0.], [0.])[0]); print(f'ELEVATION0 = {ZREF!r}   <- copy into config.py')
# --- streets: config.STREETS maps a part of the OSM name to properties, see districts/_template/config.py
STREETS = district.opt('STREETS', {}); STRIPED = district.opt('STRIPED_KERBS', False)      # black and white kerbs on main streets
def street(t, key, default=None): nm = t.get('name', ''); return next((v[key] for k, v in STREETS.items() if k in nm and key in v), default)
# --- underpasses missing from the DEM: depth profile by distance to the bridge, 1:2 side slopes
PITS = [(np.array(u['bridge'], float), u['depth'], unary_union([g for i, t, g in osm.roads(('secondary', 'primary', 'tertiary')) if t.get('name') == u['street'] and g.distance(Point(u['bridge'])) < 420])) for u in district.opt('UNDERPASSES', [])]
PIT_ROADS = PITS[0][2] if len(PITS) == 1 else unary_union([q[2] for q in PITS])
def carve(x, y):
    p = shapely.points(x, y); out = np.zeros(len(p))
    for at, depth, road in PITS:
        d = shapely.distance(road, p); r = np.hypot(np.asarray(x)-at[0], np.asarray(y)-at[1]); t = np.clip((300-r)/230, 0, 1); dep = depth*t*t*(3-2*t); out = np.maximum(out, dep*np.clip(1-(d-10)/np.maximum(dep*2, .1), 0, 1))
    return out
gx, gy = X0+np.arange(NX)*STEP, Y0+np.arange(NY)*STEP; GX, GY = np.meshgrid(gx, gy)
Z0 = raster(DEM, R['dem'], GX, GY)-ZREF
# SRTM slope is too steep next to houses (real yards are graded): pull terrain towards each building's median level +-0.35 m
_w = np.zeros(Z0.shape); _t = np.zeros(Z0.shape); _pts = shapely.points(GX, GY)
for _, _, p_ in osm.buildings(60):
    if p_.area < 150: continue
    d_ = shapely.distance(p_, _pts); m_ = np.median(Z0[d_ < 6]) if (d_ < 6).any() else 0; w_ = np.clip(1-(d_-5)/28, 0, 1)**2*min(1, p_.area/600)+1e-12
    _t += w_*(m_+np.clip(Z0-m_, -.35, .35)); _w += w_
_k = np.clip(_w, 0, 1); Z0 = gaussian_filter(Z0*(1-_k)+_t/np.maximum(_w, 1e-9)*_k, 1.0)
ZG = Z0-carve(GX.ravel(), GY.ravel()).reshape(GX.shape)
def H(x, y, Z=ZG):
    """exact interpolation on the terrain triangles (diagonal SW-NE)"""
    u = (np.asarray(x, float)-X0)/STEP; v = (np.asarray(y, float)-Y0)/STEP; i = np.clip(np.floor(u).astype(int), 0, NX-2); j = np.clip(np.floor(v).astype(int), 0, NY-2)
    u = u-i; v = v-j; a, b, c, d = Z[j, i], Z[j, i+1], Z[j+1, i+1], Z[j+1, i]
    return np.where(u >= v, a+(b-a)*u+(c-b)*v, a+(c-d)*u+(d-a)*v)

# --- class polygons
DROP = LY('DROP_WAYS', set()); RW = LY('ROAD_WIDTH', None)
def polys(pred):
    return [Polygon(osm.pts(w)).buffer(0) for w in osm.W.values() if w['id'] not in DROP and pred(w.get('tags', {})) and len(w['nodes']) > 3 and w['nodes'][0] == w['nodes'][-1]]
def mpolys(pred):
    """the same for multipolygon relations, holes included"""
    out = []
    for r in osm.R.values():
        if r['id'] in DROP or not pred(r.get('tags', {})): continue
        m = {k: [LineString(osm.pts(osm.W[q['ref']])) for q in r.get('members', []) if q['type'] == 'way' and (q.get('role') or 'outer') == k and q['ref'] in osm.W and len(osm.pts(osm.W[q['ref']])) > 1] for k in ('outer', 'inner')}
        o, i = (unary_union([p for p in shapely.get_parts(shapely.polygonize([unary_union(v)]))]) if v else Polygon() for v in (m['outer'], m['inner'])); out.append(o.difference(i).buffer(0))
    return out
PARKING = lambda t: t.get('amenity') == 'parking' and 'building' not in t and t.get('parking', 'surface') not in ('underground', 'multi-storey', 'rooftop')
def width(t):
    """carriageway width.  Set it per street in config.STREETS after measuring the spacing of opposite OSM carriageways"""
    h = t['highway']; n = int(t.get('lanes', 0) or 0)
    if h in ('primary', 'secondary'): w = street(t, 'width', 8.0); return w.get(n, w[0]) if isinstance(w, dict) else w
    if h == 'tertiary': return 7.0
    if h == 'secondary_link': return 6.0
    if h == 'residential': return 6.5
    return 3.6 if t.get('service') == 'driveway' else 4.8
def rpoly(i, t, g):
    if RW is not None:
        r = RW(i, t, g) if callable(RW) else RW.get(i)
        if r is not None: return r if isinstance(r, shapely.Geometry) else g.buffer(r/2) if r > 0 else Polygon()
    return g.buffer(width(t)/2)
def lines(kinds): return [(i, t, g) for i, t, g in osm.roads(kinds) if i not in DROP and g.intersects(EXT)]
def rounded(g, r): return g.buffer(r).buffer(-r)
MAINL = lines(('primary', 'secondary', 'secondary_link', 'residential', 'tertiary'))
main_raw = unary_union([rpoly(i, t, g) for i, t, g in MAINL])
# real grass medians ('median' = spacing of the two OSM carriageways): rounding the junction corners must not pave them over
DUAL = [(t, g) for _, t, g in MAINL if t['highway'] in ('primary', 'secondary') and t.get('oneway') == 'yes' and street(t, 'median')]
median = unary_union([g.buffer(round(street(t, 'median')/2+.95, 6), single_sided=True) for t, g in DUAL]).difference(rounded(main_raw, .6)).buffer(-.5).buffer(.5)
main = rounded(main_raw, 5).difference(median)
_mx = LY('MAIN_EXTRA', Polygon())
if not _mx.is_empty: main = rounded(main.union(_mx), 1.5).difference(median)
yard = unary_union([rpoly(i, t, g) for i, t, g in lines(('service', 'unclassified'))]+polys(PARKING)+mpolys(PARKING))
APPROACH = LY('APPROACH', [])
def approach(bid, e, w):
    c = ring(next(p for i, _, p in osm.buildings(60) if i == bid), .25); a, b = c[e], c[(e+1) % len(c)]; d = (b-a)/np.hypot(*(b-a)); n = np.array([d[1], -d[0]]); m = (a+b)/2; hit = [k for k in np.arange(4, 34, .5) if yard.union(main).contains(Point(m+n*k))]; k = (hit[0] if hit else 18)+1
    return Polygon([m-d*w/2, m+d*w/2, m+d*w/2+n*k, m-d*w/2+n*k])
yard = rounded(yard.union(unary_union([approach(*q) for q in APPROACH])).union(LY('ASPHALT', Polygon())), 2.5).difference(LY('FORECOURT', Polygon()))
_yd, _yc = LY('YARD_DIRECT', Polygon()), LY('YARD_CUT', Polygon())
if not _yd.is_empty: yard = yard.union(rounded(yard.union(_yd), 1.0))
if not _yc.is_empty: yard = yard.difference(_yc).difference(LY('FORECOURT', Polygon()))
bld = osm.buildings(60); blds = unary_union([p for _, _, p in bld])
foot = [g.buffer({'pedestrian': 3, 'path': .7, 'steps': 1.2}.get(t['highway'], 1.1)) for _, t, g in lines(('footway', 'pedestrian', 'path', 'steps', 'cycleway')) if t.get('footway') != 'crossing']
xwalk = unary_union([g.buffer(2.2) for _, t, g in lines(('footway',)) if t.get('footway') == 'crossing']).intersection(median)      # paved gaps where crossings cut the median
walk = unary_union(foot+[xwalk]+polys(lambda t: t.get('highway') in ('pedestrian', 'footway') and t.get('area') == 'yes')+[LY('WALK_EXTRA', Polygon())]).difference(LY('WALK_CUT', Polygon()))
aprons = unary_union([p.buffer(1.0, join_style=2) for _, t, p in bld if p.area > 150])       # concrete strip around houses (otmostka)
pitch = unary_union(polys(lambda t: t.get('leisure') in ('pitch', 'track')) or [Polygon()]); play = unary_union(polys(lambda t: t.get('leisure') == 'playground') or [Polygon()])
deck = unary_union([g for i, t, g in [(w['id'], w['tags'], LineString(osm.pts(w))) for w in osm.W.values() if w.get('tags', {}).get('bridge') == 'yes']]).buffer(5.5, cap_style=2)
deck = unary_union([unary_union([g for g in shapely.get_parts(deck) if g.intersects(c)]).convex_hull for c in shapely.get_parts(deck.buffer(25))]).intersection(EXT) if not deck.is_empty else deck          # one hull per bridge
PK = LY('paved', lambda osm: {})(osm); roads_ = main.union(yard); PK = {k: g.difference(roads_) for k, g in PK.items()}
track = unary_union([p for p in getattr(pitch, 'geoms', [pitch]) if p.area > 3000]); ring_ = track.difference(track.buffer(-4.2)); inner_ = track.buffer(-4.2)
def goals(p):
    """ends of a school field: [(x, y, dx, dy)] goal centres looking into the field"""
    r = np.array(p.minimum_rotated_rectangle.exterior.coords)[:4]; e = [r[1]-r[0], r[2]-r[1]]; i = int(np.hypot(*e[1]) > np.hypot(*e[0])); L = np.hypot(*e[i]); d = e[i]/L; c = r.mean(0); return [(*(c-d*(L/2-13)), *d), (*(c+d*(L/2-13)), *-d)]
GOALS = [q for p in shapely.get_parts(inner_) if p.area > 0 for q in goals(p) if EXT.contains(Point(q[0], q[1]))]; worn = unary_union([Point(x+dx*5, y+dy*5).buffer(8) for x, y, dx, dy in GOALS]+[Point(x, y).buffer(5) for x, y, *_ in GOALS]).intersection(inner_).union(LY('WORN_EXTRA', Polygon()))
C = {}; used = Polygon()
for name, g in [*LY('OVER_ROADS', {}).items(), *PK.items(), ('main', main), ('yard', yard), ('walk', walk), ('apron', aprons), ('play', play), ('track', ring_), ('worn', worn), ('infield', inner_), ('pitch', pitch), ('grass', EXT)]:
    g = g.intersection(EXT).difference(used).buffer(0); used = used.union(g) if name != 'grass' else used; C[name] = g
PV = lambda c: (('paver', c), 2.6, KERB)
MATS = LY('materials', lambda PV, K: {})(PV, KERB)
SURF = {**MATS,
        'main': (('asphalt', '#fff6ea'), 15, 0), 'yard': (('asphalt_yard', '#ffffff'), 12.5, 0), 'walk': (('asphalt_yard', '#f4ead9'), 3.1, KERB), 'apron': (('concrete', '#b3aea4'), 4, KERB+.02), 'play': (('soil', '#ffffff'), 4, KERB),
        'track': (('asphalt_yard', '#d9cfc4'), 7, KERB), 'worn': (('soil', '#e8d6bf'), 5, KERB), 'infield': (('grass', '#e9e6c4'), 10, KERB), 'pitch': (('soil', '#f2d9c0'), 4.4, KERB), 'grass': (('grass', '#f4ecd8'), 11.3, KERB)}
PUT = None                                        # set by build(): PUT(node, polygon, material, uvscale, offset) drapes any polygon exactly

def build(S):
    i, j = np.meshgrid(np.arange(NX-1), np.arange(NY-1)); i = i.ravel(); j = j.ravel()
    a, b, c, d = [np.stack([gx[i+p], gy[j+q]], 1) for p, q in ((0, 0), (1, 0), (1, 1), (0, 1))]
    tris = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)]); tp = shapely.polygons(tris); tree = shapely.STRtree(tp)
    sat = np.asarray(Image.open(f'{DIR}/data/sat.jpg').resize((1536, 1536), 1), float)/255
    sat = np.dstack([gaussian_filter(sat[..., k], 3) for k in range(3)]); mean = sat.mean((0, 1))
    def tint(P): return np.clip(np.stack([raster(sat[..., k], R['sat'], P[:, 0], P[:, 1])/mean[k] for k in range(3)], 1)**.75, .62, 1.45)
    def put(node, g, mat, sc, off, Z=ZG, colour=False):
        """clip terrain triangles by polygon g and emit"""
        if g.is_empty: return
        for part in getattr(g, 'geoms', [g]):
            if part.geom_type != 'Polygon' or part.area < .05: continue
            shapely.prepare(part); idx = tree.query(part, predicate='intersects'); ins = shapely.contains_properly(part, tp[idx])
            P = [tris[idx[ins]].reshape(-1, 2)]; T = [np.arange(len(P[0])).reshape(-1, 3)]; n = len(P[0])
            cl = shapely.get_parts(shapely.intersection(tp[idx[~ins]], part)); cl = cl[(shapely.get_type_id(cl) == 3) & (shapely.area(cl) > 1e-4)]
            for q in shapely.orient_polygons(cl):
                rs = [np.asarray(q.exterior.coords)[:-1]]+[np.asarray(r.coords)[:-1] for r in q.interiors]; v = np.vstack(rs)
                t = earcut.triangulate_float64(v, np.cumsum([len(r) for r in rs]).astype('u4')).reshape(-1, 3); 
                cr = cross2(v[t[:, 1]]-v[t[:, 0]], v[t[:, 2]]-v[t[:, 0]]); t[cr < 0] = t[cr < 0][:, ::-1]
                P.append(v); T.append(t+n); n += len(v)
            P = np.vstack(P); S.add(node, mat, np.column_stack([P, H(P[:, 0], P[:, 1], Z)+off]), P/sc, np.vstack(T), tint(P) if colour else None)
    for k, g in C.items():
        m, sc, off = SURF[k]; put('ground_'+k, g, m, sc, off, colour=m[0] in ('grass', 'soil'))          # COLOR_0 must exist wherever grass/soil is used (render.py multiplies by it)
    # underlay 8 cm below: hairline cracks between surface classes show asphalt, not sky.  Same terrain facets, shared vertices, whole cells inside EXT only
    GX, GY = np.meshgrid(gx, gy); P = np.column_stack([GX.ravel(), GY.ravel()]); inn = shapely.contains_xy(EXT, *P.T).reshape(GX.shape); k = lambda i, j: j*len(gx)+i
    ok = (inn[j, i] & inn[j, i+1] & inn[j+1, i+1] & inn[j+1, i]); I, Jj = i[ok], j[ok]
    S.add('ground_base', SURF['main'][0], np.column_stack([P, H(*P.T)-.08]), P/15, np.concatenate([np.stack([k(I, Jj), k(I+1, Jj), k(I+1, Jj+1)], 1), np.stack([k(I, Jj), k(I+1, Jj+1), k(I, Jj+1)], 1)]))
    global PUT; PUT = put
    # kerbs along asphalt edges
    asph = unary_union([C['main'], C['yard']]).buffer(0)
    def ring(r, mat):
        r = shapely.segmentize(r, 3.0); v = np.asarray(r.coords); v = v[np.r_[True, np.hypot(*np.diff(v, axis=0).T) > .02]]
        if len(v) < 4: return
        d = np.diff(v, axis=0); L = np.hypot(*d.T); n = np.column_stack([d[:, 1], -d[:, 0]])/L[:, None]; s = np.r_[0, np.cumsum(L)]/3
        vn = np.vstack([n[-1:]+n[:1], n[:-1]+n[1:], n[-1:]+n[:1]]); vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), .5); o = v+vn*.16
        mid = (v[1:]+v[:-1])/2+n*.3; keep = shapely.contains_xy(EXT.buffer(-.5), mid[:, 0], mid[:, 1]) & ~shapely.contains_xy(blds, mid[:, 0], mid[:, 1])
        z, zo = H(*v.T), H(*o.T); A, Bq, Oa, Ob = v[:-1][keep], v[1:][keep], o[:-1][keep], o[1:][keep]; za, zb, zc, zd = z[:-1][keep], z[1:][keep], zo[:-1][keep], zo[1:][keep]
        top = KERB+.035; s0, s1 = s[:-1][keep], s[1:][keep]; k = len(A)
        f = np.stack([np.column_stack([A, za-.05]), np.column_stack([A, za+top]), np.column_stack([Bq, zb+top]), np.column_stack([Bq, zb-.05])], 1)
        t = np.stack([np.column_stack([A, za+top]), np.column_stack([Oa, zc+top]), np.column_stack([Ob, zd+top]), np.column_stack([Bq, zb+top])], 1)
        w = np.stack([np.column_stack([s0, 0*s0]), np.column_stack([s0, 0*s0+.1]), np.column_stack([s1, 0*s1+.1]), np.column_stack([s1, 0*s1])], 1)
        # asphalt polygon is CCW -> outward normal points to the verge; kerb face looks back at the road
        S.add('kerbs', mat, f.reshape(-1, 3), w.reshape(-1, 2)); S.add('kerbs', mat, t[:, ::1].reshape(-1, 3), w.reshape(-1, 2))
    painted = unary_union([g for _, t, g in MAINL if t['highway'] in ('primary', 'secondary')]).buffer(9)
    for p in shapely.get_parts(shapely.orient_polygons(shapely.multipolygons(shapely.get_parts(asph)))):
        for r in [p.exterior, *p.interiors]:
            if r.length > 4: ring(LineString(r.coords), ('curb', '#ffffff') if STRIPED and r.length > 60 and LineString(r.coords).intersection(painted).length > .6*r.length else ('concrete', '#b9b6ae'))
    # bridge deck over the underpass
    if not deck.is_empty:
        Zd = Z0.copy()
        for part in getattr(deck, 'geoms', [deck]):
            v = np.asarray(shapely.segmentize(shapely.orient_polygons(part).exterior, 4).coords); z = H(*v.T, Zd)+.06; n = len(v)-1
            put('bridge', part, ('asphalt', '#ffffff'), 15, .06, Zd)
            side = np.stack([np.column_stack([v[:-1], z[:-1]-1.1]), np.column_stack([v[1:], z[1:]-1.1]), np.column_stack([v[1:], z[1:]+.25]), np.column_stack([v[:-1], z[:-1]+.25])], 1).reshape(-1, 3)
            L = np.r_[0, np.cumsum(np.hypot(*np.diff(v, axis=0).T))]/4; uv = np.stack([np.column_stack([L[:-1], 0*L[1:]]), np.column_stack([L[1:], 0*L[1:]]), np.column_stack([L[1:], 0*L[1:]+.3]), np.column_stack([L[:-1], 0*L[1:]+.3])], 1).reshape(-1, 2)
            S.add('bridge', ('concrete', '#a9a59c', None, 'ds'), side, uv)
            P = np.array(part.exterior.coords)[:-1]; t = earcut.triangulate_float64(P, np.array([len(P)], 'u4')).reshape(-1, 3); S.add('bridge', ('concrete', '#8d8a83', None, 'ds'), np.column_stack([P, H(*P.T, Zd)-1.1]), P/4, t)
            rails = PIT_ROADS.buffer(22)                # parapet railing above the underpass only
            for a, b, za, zb in zip(v[:-1], v[1:], z[:-1], z[1:]):
                if rails.contains(Point((a+b)/2)) and not PIT_ROADS.buffer(3).crosses(LineString([a, b])) or PIT_ROADS.distance(Point((a+b)/2)) < 11:
                    for h0, h1 in ((.3, .36), (.65, .70), (1.0, 1.08)): S.add('bridge', ('paint', '#5d6b66', .6, 'ds'), [[*a, za+h0], [*b, zb+h0], [*b, zb+h1], [*a, za+h1]], [[0, 0], [1, 0], [1, .1], [0, .1]])
    # diorama skirt
    v = np.asarray(shapely.segmentize(shapely.orient_polygons(EXT).exterior, 4).coords); z = H(*v.T)+KERB; zb = float(ZG.min())-6; L = np.r_[0, np.cumsum(np.hypot(*np.diff(v, axis=0).T))]/4
    S.add('ground_skirt', ('soil', '#b59f86'), np.stack([np.column_stack([v[:-1], 0*z[1:]+zb]), np.column_stack([v[1:], 0*z[1:]+zb]), np.column_stack([v[1:], z[1:]]), np.column_stack([v[:-1], z[:-1]])], 1).reshape(-1, 3),
          np.stack([np.column_stack([L[:-1], 0*L[1:]]), np.column_stack([L[1:], 0*L[1:]]), np.column_stack([L[1:], (z[1:]-zb)/4]), np.column_stack([L[:-1], (z[:-1]-zb)/4])], 1).reshape(-1, 2), col=np.ones((4*len(L[1:]), 3)))
