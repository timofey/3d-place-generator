"""Road markings: lane dashes, double centre line, zebras (white, or white+yellow with config.YELLOW_ZEBRAS), stop lines, arrows,
mapped noise strips, painted islands from config.PAINTED_ISLANDS."""
import json, math, numpy as np, shapely
from shapely.geometry import Polygon, LineString, Point, MultiPolygon
from shapely.ops import unary_union
from shapely import affinity
import ground, district; from ground import H, MAINL, width, street, EXT, C; from geo import *
WHITE, YEL, CREAM = ('paint', '#d8d6cd', .8), ('paint', '#d3ab4a', .8), ('paint', '#d6ccb0', .8); OFF = .02
NODES = [(Point(to_xy(e['lat'], e['lon'])), e['tags']) for e in json.load(open(f'{DIR}/data/osm_nodes.json'))['elements']]; NODES = [q for q in NODES if EXT.contains(q[0])]
BIG = ('primary', 'secondary'); ROADS = [(t, g) for _, t, g in MAINL]
def frame(g, s):
    """point, forward unit, left unit at distance s along g"""
    a, b = g.interpolate(max(0, s-1)), g.interpolate(min(g.length, s+1)); d = np.array([b.x-a.x, b.y-a.y]); d /= max(np.hypot(*d), 1e-9); p = g.interpolate(s); return np.array([p.x, p.y]), d, np.array([-d[1], d[0]])
def crossings():
    """[(tags, road, s, point, crossing tags)] one per carriageway"""
    out = []
    for z, t in NODES:
        if t.get('highway') != 'crossing': continue
        c = [(g.distance(z), i) for i, (_, g) in enumerate(ROADS) if g.distance(z) < 1.5]
        if c: i = min(c)[1]; out.append((*ROADS[i], ROADS[i][1].project(z), z, t))
    return out
X = crossings()
def build(S):
    if district.opt('CUSTOM_MARKINGS', False): return        # the district draws its own (other countries' rules)
    main = C['main']; inner = main.buffer(-.12); shapely.prepare(inner); put = ground.PUT; ZB = unary_union([z.buffer(5.8) for *_, z, _ in X]); shapely.prepare(ZB)
    sig = [z for *_, z, t in X if t.get('crossing') == 'traffic_signals']+[p for p, t in NODES if t.get('highway') == 'traffic_signals']
    # junction areas: where carriageways of different streets overlap
    nm = {}
    for t, g in ROADS:
        if t['highway'] in BIG: nm.setdefault(t.get('name'), []).append(g.buffer(width(t)/2))
    U = [unary_union(v) for v in nm.values()]; J = unary_union([a.intersection(b) for i, a in enumerate(U) for b in U[i+1:]]+[g.buffer(3) for t, g in ROADS if t['highway'] == 'secondary_link']).buffer(1); shapely.prepare(J)
    def strip(l, a, b, w, mat=WHITE):
        n = max(1, int(np.ceil((b-a)/1.5))); q = np.array([(p.x, p.y) for p in (l.interpolate(a+(b-a)*k/n) for k in range(n+1))]); d = np.diff(q, axis=0); L = np.hypot(*d.T)
        if L.min() < 1e-3: return
        nn = np.column_stack([-d[:, 1], d[:, 0]])/L[:, None]*w/2; A, B = q[:-1], q[1:]; P = np.stack([A-nn, B-nn, B+nn, A+nn], 1); ok = shapely.contains_xy(inner, *P.mean(1).T); P = P[ok].reshape(-1, 2)
        if len(P): S.add('markings', mat, np.column_stack([P, H(P[:, 0], P[:, 1])+OFF]), P/2)
    def dashed(l, on, off, w, solid_near=0, mat=WHITE, skip=None):
        s = 1.
        while s+on < l.length:
            m = l.interpolate(s+on/2)
            e = s+on+(off if solid_near and any(m.distance(z) < solid_near for z in zz) else 0)
            if not any(ZB.contains(l.interpolate(q)) for q in (s, e)) and not J.contains(m) and not (skip and skip(m)): strip(l, s, e, w, mat)
            s += on+off
    off_ = lambda g, d: [l for l in shapely.get_parts(g.offset_curve(d)) if l.length > 5]
    for t, g in ROADS:
        if t['highway'] not in BIG or g.length < 12: continue
        W = width(t); n = 3 if W > 9 else 2; zz = [z for *_, z, _ in X if g.distance(z) < 2]
        for k in range(1, n): [dashed(l, 3, 3, .14, 22) for l in off_(g, W/2-k*W/n)]
        if street(t, 'undivided'):           # both directions on one carriageway
            [dashed(l, 4, 0, .12, mat=CREAM, skip=lambda m: not inner.contains(Point(m.x, m.y).buffer(1))) for l in off_(g, W/2-.13)]
        if street(t, 'edge_lines'):                       # yellow kerb line at crossings, white edge line elsewhere
            for l in off_(g, -W/2+.35): dashed(l, 4, 0, .12, mat=YEL, skip=lambda m: not any(m.distance(z) < 28 for z in zz)); dashed(l, 4, 0, .10, skip=lambda m: any(m.distance(z) < 28 for z in zz))
    bars = lambda p, d, n, W, half, w0, w1: [Polygon([p+n*(u+w0)-d*half, p+n*(u+w1)-d*half, p+n*(u+w1)+d*half, p+n*(u+w0)+d*half]) for u in np.arange(-W/2+.2, W/2-.5, 1.0)]
    for t, g, s, z, ct in X:
        p, d, n = frame(g, s); W = width(t); big = t['highway'] in BIG; h = 2.6 if big else 2.0
        put('markings', MultiPolygon(bars(p, d, n, W, h, 0, .5)).buffer(0).intersection(inner), WHITE, 2, OFF)
        if big and district.opt('YELLOW_ZEBRAS', False): put('markings', MultiPolygon(bars(p, d, n, W, h, .5, 1.0)).buffer(0).intersection(inner), YEL, 2, OFF)
        if big and ct.get('crossing') == 'traffic_signals': q = p-d*(h+2.2); strip(LineString([q-n*(W/2-.2), q+n*(W/2-.2)]), 0, W-.4, .4)
    # lane arrows ahead of signalled junctions
    def arrow(p, d, n, kind):
        parts = [[(-2.2, -.08), (1.2, -.08), (1.2, .08), (-2.2, .08)], [(1.2, -.35), (2.4, 0), (1.2, .35)]] if 'S' in kind else [[(-2.2, -.08), (.4, -.08), (.4, .08), (-2.2, .08)]]
        for c, m in (('L', 1), ('R', -1)):
            if c in kind: parts += [[(-.3, 0), (.3, m*.65), (.15, m*.8), (-.5, m*.12)], [(.75, m*1.05), (-.05, m*.95), (.5, m*.45)]]
        for q in parts:
            g = Polygon([p+d*a+n*b for a, b in q]).buffer(0).intersection(inner)
            if not g.is_empty: put('markings', g, WHITE, 2, OFF)
    Jc = [p for p, t in NODES if t.get('highway') == 'traffic_signals']
    for t, g in ROADS:
        if t['highway'] not in BIG or not Jc: continue
        W = width(t); n_ = 3 if W > 9 else 2
        for s in np.arange(6, g.length-4, 2.0):
            p, d, n = frame(g, s); q = Point(p); dz = min(q.distance(z) for z in Jc); ahead = min(Jc, key=q.distance); fwd = (ahead.x-p[0])*d[0]+(ahead.y-p[1])*d[1]
            if fwd > 0 and any(abs(dz-x) < 1.0 for x in (34, 54)) and abs((ahead.x-p[0])*n[0]+(ahead.y-p[1])*n[1]) < 14 and not ZB.buffer(3).contains(q) and not J.contains(q):
                for k in range(n_): arrow(p+n*(W/2-(k+.5)*W/n_), d, n, 'SL' if k == 0 else 'SR' if k == n_-1 else 'S')
    # painted island
    for q in district.opt('PAINTED_ISLANDS', []):
        isl = Polygon(q).intersection(inner)
        if isl.is_empty: continue
        c = np.array(isl.centroid.coords[0]); lines = unary_union([LineString([c+np.array([-40, k]), c+np.array([40, k+30])]).buffer(.22) for k in np.arange(-60, 40, 2.2)]); put('markings', isl.difference(isl.buffer(-.2)).union(isl.intersection(lines)), WHITE, 2, OFF)
    # paired noise strips: OSM traffic_calming=bump nodes coincide with the strips visible on satellite
    nb = 0
    for p, t in NODES:
        if 'traffic_calming' not in t: continue
        c = min(((g.distance(p), width(q), g) for q, g in ROADS if q['highway'] in BIG), key=lambda q: q[0])
        if c[0] > 3: continue
        s0 = c[2].project(p); nb += 1
        for u in (-1.9, -.8, .8, 1.9): q, d, n = frame(c[2], s0+u); strip(LineString([q-n*(c[1]/2-.3), q+n*(c[1]/2-.3)]), 0, c[1]-.6, .45)
    mx = ground.LY('MARKINGS_EXTRA', None); mx = mx(C) if callable(mx) else mx
    if mx is not None and not mx.is_empty: put('markings', mx, WHITE, 2, OFF)
    print(f'markings: {len(X)} crossings, {nb} noise strips')
