"""Street furniture and outdoor equipment.  Source tags: PHOTO = modelled from photos, MAP = position mapped in OSM, RULE = placed by a spacing rule."""
import math, numpy as np, mapbox_earcut as earcut, shapely
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import unary_union
from shapely.geometry.polygon import orient
import ground, markings, district; from ground import H, C, EXT, KERB, osm, street
from geo import *
FENCE = getattr(district.part('styles'), 'FENCE', {}); cfg = district.cfg
P_ = lambda c, r=.7, f=None: ('paint', c, r) if f is None else ('paint', c, r, f)
Z = lambda x, y: float(H(x, y))+KERB
class Kit:
    """primitives in a local frame: origin (x,y,z), yaw degrees; local x = right, y = forward"""
    def __init__(s, S, node, x, y, yaw=0, z=None): s.S, s.node = S, node; s.o = np.array([x, y, Z(x, y) if z is None else z]); a = math.radians(yaw); s.R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    def w(s, p): return np.asarray(p, float)@s.R.T+s.o
    def box(s, m, c, d, sc=1.):
        (x, y, z), (a, b, h) = c, np.array(d)/2; V = []; U = []
        for q in (((-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)), ((1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)), ((1, 1, -1), (-1, 1, -1), (-1, 1, 1), (1, 1, 1)), ((-1, 1, -1), (-1, -1, -1), (-1, -1, 1), (-1, 1, 1)), ((-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)), ((-1, 1, -1), (1, 1, -1), (1, -1, -1), (-1, -1, -1))):
            v = np.array(q)*[a, b, h]+[x, y, z]; V.append(v); e = np.linalg.norm(v[1]-v[0]), np.linalg.norm(v[3]-v[0]); U.append([(0, 0), (e[0]/sc, 0), (e[0]/sc, e[1]/sc), (0, e[1]/sc)])
        s.S.add(s.node, m, s.w(np.vstack(V)), np.vstack(U))
    def tube(s, m, p0, p1, r0, r1=None, k=8, caps=False):
        p0, p1 = np.array(p0, float), np.array(p1, float); r1 = r0 if r1 is None else r1; d = p1-p0; L = np.linalg.norm(d); d /= L; a = np.cross(d, [0, 0, 1.] if abs(d[2]) < .9 else [1., 0, 0]); a /= np.linalg.norm(a); b = np.cross(d, a); t = np.linspace(0, 2*math.pi, k+1); c = np.cos(t)[:, None]*a+np.sin(t)[:, None]*b
        v = np.vstack([p0+c*r0, p1+c*r1]); n = k+1; i = np.arange(k); T = np.vstack([np.column_stack([i, i+n, i+1]), np.column_stack([i+1, i+n, i+n+1])]); s.S.add(s.node, m, s.w(v), np.vstack([np.column_stack([t/6.28, 0*t]), np.column_stack([t/6.28, 0*t+L])]), T[:, ::-1])
        if caps: s.S.add(s.node, m, s.w(np.vstack([p1, p1+c*r1])), np.zeros((n+1, 2)), np.column_stack([0*i, i+1, i+2])[:, ::-1])
    def path(s, m, pts, r, k=6): [s.tube(m, a, b, r, k=k) for a, b in zip(pts, pts[1:])]
    def ball(s, m, c, r, k=10): s.lathe(m, [(r*math.sin(t), -r*math.cos(t)) for t in np.linspace(0, math.pi, k//2+2)], c, k)
    def lathe(s, m, prof, c=(0, 0, 0), k=48, sc=1.):
        """surface of revolution, profile [(r,z)] bottom->top of the outside"""
        t = np.linspace(0, 2*math.pi, k+1); pr = np.array(prof); l = np.r_[0, np.cumsum(np.hypot(*np.diff(pr, axis=0).T))]
        v = np.vstack([np.column_stack([r*np.cos(t), r*np.sin(t), 0*t+z])+c for r, z in pr]); uv = np.vstack([np.column_stack([t*max(pr[:, 0].max(), .2)/sc, 0*t+q/sc]) for q in l]); n = k+1; T = [(i*n+j, i*n+j+1, (i+1)*n+j+1) for i in range(len(pr)-1) for j in range(k)]+[(i*n+j, (i+1)*n+j+1, (i+1)*n+j) for i in range(len(pr)-1) for j in range(k)]; s.S.add(s.node, m, s.w(v), uv, np.array(T))
    def quad(s, m, pts, uv=((0, 0), (1, 0), (1, 1), (0, 1))): s.S.add(s.node, m, s.w(pts), uv)
    def icon(s, i, c, w, h, two=False):
        """textures.icons cell i on a vertical board facing local -y"""
        e = .01; u0, u1, v0, v1 = (i % 4+e)/4, (i % 4+1-e)/4, (i//4+e)/2, (i//4+1-e)/2; x, y, z = c; m = ('icons', '#ffffff', .5)
        s.quad(m, [(x-w/2, y, z-h/2), (x+w/2, y, z-h/2), (x+w/2, y, z+h/2), (x-w/2, y, z+h/2)], [(u0, v1), (u1, v1), (u1, v0), (u0, v0)])
        back = [(x+w/2, y+.03, z-h/2), (x-w/2, y+.03, z-h/2), (x-w/2, y+.03, z+h/2), (x+w/2, y+.03, z+h/2)]; s.quad(m if two else P_('#8d9194'), back, [(u0, v1), (u1, v1), (u1, v0), (u0, v0)])
def extrude(S, node, mat, poly, h, sc=1.2, top=None):
    for p in shapely.get_parts(shapely.segmentize(shapely.get_parts(shapely.get_parts(poly)), 2.0)):   # segmentize may split pinched rings
        if p.geom_type != 'Polygon' or p.area < .02: continue
        p = orient(p); rs = [np.array(r.coords)[:-1] for r in [p.exterior, *p.interiors]]; v = np.vstack(rs); z = H(*v.T)+KERB; t = earcut.triangulate_float64(v, np.cumsum([len(r) for r in rs]).astype('u4')).reshape(-1, 3); cr = cross2(v[t[:, 1]]-v[t[:, 0]], v[t[:, 2]]-v[t[:, 0]]); t[cr < 0] = t[cr < 0][:, ::-1]; S.add(node, top or mat, np.column_stack([v, z+h]), v/sc, t)
        for r in rs:
            a, b = r, np.roll(r, -1, 0); za, zb = H(*a.T)+KERB, H(*b.T)+KERB; L = np.hypot(*(b-a).T); u = np.r_[0, np.cumsum(L)[:-1]]/sc
            S.add(node, mat, np.stack([np.column_stack([a, za-.1]), np.column_stack([b, zb-.1]), np.column_stack([b, zb+h]), np.column_stack([a, za+h])], 1).reshape(-1, 3), np.stack([np.column_stack([u, 0*u]), np.column_stack([u+L/sc, 0*u]), np.column_stack([u+L/sc, 0*u+(h+.1)/sc]), np.column_stack([u, 0*u+(h+.1)/sc])], 1).reshape(-1, 2))
def lamp3(S, x, y, yaw=0):                        # PHOTO: black post, three cream globes
    k = Kit(S, 'park_lamps', x, y, yaw); b = P_('#1f2326', .5); g = P_('#efe6c6', .25); k.tube(b, (0, 0, 0), (0, 0, .7), .09, .07); k.tube(b, (0, 0, .7), (0, 0, 3.7), .045, .035)
    for s in (-1, 1): k.path(b, [(0, 0, 2.9), (s*.28, 0, 2.85), (s*.48, 0, 3.05), (s*.48, 0, 3.3)], .022, 5); k.ball(g, (s*.48, 0, 3.52), .2)
    k.ball(g, (0, 0, 3.92), .21)
def bench(S, x, y, yaw, L=3.6):                   # PHOTO: long red slatted bench, black arched frame; faces local -y
    k = Kit(S, 'park_benches', x, y, yaw); r, b = P_('#9c4a45', .6), P_('#1c1f21', .5)
    for i in range(4): k.box(r, (0, -.2+i*.12, .45), (L, .1, .04))
    for i in range(3): k.box(r, (0, .27+i*.03, .6+i*.14), (L, .03, .1))
    for u in (-L/2, 0, L/2): k.path(b, [(u, -.25, 0), (u, -.25, .62), (u, .22, .62)], .022, 5); k.path(b, [(u, .2, 0), (u, .25, .45), (u, .4, 1.15)], .022, 5)
    k.tube(P_('#2a2d2e'), (L/2+.45, 0, 0), (L/2+.45, 0, .7), .17, .19, 10)
# ---------------------------------------------------------------- streets
def mast(S, x, y, yaw, arms=2):                   # PHOTO: ~10 m steel pole, double outreach on medians
    k = Kit(S, 'street_lamps', x, y, yaw); m = P_('#8e9394', .5); k.tube(m, (0, 0, 0), (0, 0, 9.2), .11, .065, 8)
    for s in (1, -1)[:arms]: k.path(m, [(0, 0, 9.1), (s*.5, 0, 9.7), (s*1.7, 0, 10.0)], .035, 6); k.box(P_('#4d5254', .5), (s*2.0, 0, 10.02), (.75, .26, .12))
def shelter(S, x, y, yaw, wall):                  # PHOTO: red frame, dark arched roof, white panels (opening faces local -y)
    k = Kit(S, 'bus_stops', x, y, yaw); r, w = P_('#b3262b', .5), P_('#e4e2dc', .6)
    for u in (-2.5, 0, 2.5): k.tube(r, (u, .8, 0), (u, .8, 2.3), .04); k.tube(r, (u, -.7, 0), (u, -.7, 2.3), .04)
    k.box(w, (0, .82, .6), (5, .05, .9)); k.quad(('loggia', '#ffffff'), [(-2.5, .78, 1.05), (2.5, .78, 1.05), (2.5, .78, 2.2), (-2.5, .78, 2.2)], [(0, .25), (.5, .25), (.5, 0), (0, 0)])
    for h in (.15, 1.07, 2.25): k.box(r, (0, .8, h), (5.05, .07, .07))
    for s in (-1, 1): k.box(w, (s*2.5, .35, .7), (.05, .9, 1.1)); k.box(r, (s*2.5, .35, 1.28), (.07, .95, .06))
    t = np.linspace(-1, 1, 9); a = [(1.15*q, 2.35+.38*(1-q*q)) for q in t]
    for (y0, z0), (y1, z1) in zip(a, a[1:]): k.quad(P_('#4a4442', .35, 'ds'), [(-2.8, y0, z0), (2.8, y0, z0), (2.8, y1, z1), (-2.8, y1, z1)])
    k.box(P_('#8b5a3c'), (0, .45, .45), (4, .35, .05)); [k.box(P_('#444'+'444'), (u, .45, .22), (.06, .3, .44)) for u in (-1.6, 1.6)]
    if wall: [k.box(('concrete', '#e6e4de'), (s*5.4, .6, .75), (4.2, .25, 1.6), 3) for s in (-1, 1)]
    k.tube(P_('#8e9394'), (3.4, -1, 0), (3.4, -1, 2.9), .035); k.icon(1, (3.4, -1.05, 2.55), .55, .7, True)
def streets(S):
    import itertools
    n = 0
    for t, g in ground.DUAL:                      # lamps on the medians (RULE 36 m), mesh fence where config says so
        if t['highway'] not in ('primary', 'secondary'): continue
        fence = []
        for s in np.arange(2, g.length, 2.5):
            p, d, l = markings.frame(g, s); q = p+l*(street(t, 'median')/2); on = C['grass'].contains(Point(q).buffer(.6)) and ground.median.contains(Point(q)); side = d[0]+d[1]*.01 > 0
            if not on or not side: fence.append(None); continue
            fence.append(q)
            if int(s/2.5) % 14 == 7: mast(S, *q, math.degrees(math.atan2(l[1], l[0]))); n += 1
        if street(t, 'median_fence'):
            for a, b in zip(fence, fence[1:]):
                if a is None or b is None: continue
                za, zb = Z(*a), Z(*b); L = np.hypot(*(b-a)); S.add('median_fence', ('mesh', '#2f7a58', .6, 'mask'), [(*a, za+.08), (*b, zb+.08), (*b, zb+1.15), (*a, za+1.15)], [(0, 0), (L, 0), (L, 1), (0, 1)]); Kit(S, 'median_fence', *a).tube(P_('#22573f'), (0, 0, 0), (0, 0, 1.25), .035, k=5)
    for _, t, g in ground.MAINL:                  # single-arm masts on the verge
        if street(t, 'lamps') != 'verge' or t['highway'] not in ('primary', 'secondary'): continue
        for s in np.arange(12, g.length-4, 36.):
            p, d, l = markings.frame(g, s); q = p-l*(ground.width(t)/2+1.3)
            if C['grass'].contains(Point(q)): mast(S, *q, math.degrees(math.atan2(l[1], l[0])), 1); n += 1
    ns = 0
    for t, g, s, z, ct in markings.X:             # crossing signs (MAP) and signals
        if t['highway'] not in ('primary', 'secondary', 'residential'): continue
        p, d, l = markings.frame(g, s); W = ground.width(t); q = p-l*(W/2+.9)-d*2.9; yaw = math.degrees(math.atan2(d[1], d[0]))-90; k = Kit(S, 'traffic_signs', *q, yaw); pole = P_('#8e9394', .5); k.tube(pole, (0, 0, 0), (0, 0, 3.3), .04); k.icon(0, (0, -.06, 2.95), .75, .75, True); ns += 1
        if ct.get('crossing') == 'traffic_signals': k = Kit(S, 'traffic_lights', *(p-l*(W/2+1.2)-d*3.6), yaw); k.tube(pole, (0, 0, 0), (0, 0, 3.4), .06); k.icon(4, (0, -.2, 2.9), .36, .95); k.box(P_('#1b1c1e'), (0, -.05, 2.9), (.36, .24, .95))
    nb = 0
    for p, t in markings.NODES:
        if t.get('highway') != 'bus_stop' or t.get('shelter') != 'yes': continue
        g = min((g for _, t2, g in ground.MAINL if t2['highway'] in ('primary', 'secondary')), key=lambda g: g.distance(p)); q = g.interpolate(g.project(p)); v = np.array([p.x-q.x, p.y-q.y]); D = np.hypot(*v); v = v/max(D, .1); e = np.array([q.x, q.y])+v*max(D, 8.6); nb += 1
        shelter(S, *e, math.degrees(math.atan2(v[1], v[0]))-90, t.get('name') in district.opt('WALLED_STOPS', ()))
    print(f'street lamps {n}, crossing signs {ns}, shelters {nb}')
def fences(S):
    gates = unary_union([p.buffer(2.0) for p, t in markings.NODES if t.get('barrier') in ('gate', 'lift_gate', 'entrance')]); cut = unary_union([gates, ground.main, ground.yard, ground.blds.buffer(.3)]); tot = 0
    for w in osm.W.values():
        if w.get('tags', {}).get('barrier') != 'fence' or len(w['nodes']) < 2: continue
        g = LineString(osm.pts(w)).intersection(EXT).difference(cut); bars = w['id'] in FENCE; m = ('bars', FENCE.get(w['id'], '#555555'), .6, 'mask') if bars else ('corrugated', '#8a8c84', .7, 'ds')
        for l in shapely.get_parts(g):
            if l.geom_type != 'LineString' or l.length < .5: continue
            v = np.array(shapely.segmentize(l, 2.5).coords); tot += l.length
            for a, b in zip(v, v[1:]):
                za, zb = Z(*a), Z(*b); L = np.hypot(*(b-a)); h = 1.5 if bars else 1.8; S.add('fences', m, [(*a, za+.05), (*b, zb+.05), (*b, zb+h), (*a, za+h)], [(0, 1), (L, 1), (L, 0), (0, 0)]); bars and Kit(S, 'fences', *a).tube(P_(FENCE[w['id']], .6), (0, 0, 0), (0, 0, 1.6), .035, k=5)
    print(f'fences {tot:.0f} m')
COL = ['#d63a2f', '#e8b92a', '#2f6fc4', '#3f9c4a', '#e07a2c']
def play(S):
    rng = np.random.default_rng(11); n = 0; m = lambda i: P_(COL[i % 5], .5)
    def slide(k):
        for x in (-.6, .6):
            for y in (-.6, .6): k.tube(m(0), (x, y, 0), (x, y, 2.6), .05)
        k.box(m(1), (0, 0, 1.2), (1.3, 1.3, .08)); [k.quad(P_(COL[3], .5, 'ds'), q) for q in ([(-.8, -.8, 2.5), (.8, -.8, 2.5), (0, 0, 3.2), (0, 0, 3.2)], [(.8, -.8, 2.5), (.8, .8, 2.5), (0, 0, 3.2), (0, 0, 3.2)], [(.8, .8, 2.5), (-.8, .8, 2.5), (0, 0, 3.2), (0, 0, 3.2)], [(-.8, .8, 2.5), (-.8, -.8, 2.5), (0, 0, 3.2), (0, 0, 3.2)])]
        k.quad(P_('#d63a2f', .35, 'ds'), [(-.3, -.65, 1.25), (-.3, -3.2, .2), (.3, -3.2, .2), (.3, -.65, 1.25)]); [k.box(m(1), (0, .7+i*.16, .95-i*.22), (.9, .08, .05)) for i in range(5)]
    def swing(k):
        for x in (-1.6, 1.6): k.tube(m(2), (x, -.9, 0), (x, 0, 2.2), .04); k.tube(m(2), (x, .9, 0), (x, 0, 2.2), .04)
        k.tube(m(2), (-1.6, 0, 2.2), (1.6, 0, 2.2), .04)
        for x in (-.7, .7): k.box(m(1), (x, 0, .5), (.5, .25, .05)); [k.tube(P_('#777777'), (x+e, 0, .5), (x+e, 0, 2.2), .012, k=4) for e in (-.2, .2)]
    def arch(k): [k.path(m(i), [(1.5*math.cos(t), y, 1.7*math.sin(t)) for t in np.linspace(0, math.pi, 9)], .035) for i, y in ((3, -.4), (4, .4))]; [k.tube(m(1), (1.5*math.cos(t), -.4, 1.7*math.sin(t)), (1.5*math.cos(t), .4, 1.7*math.sin(t)), .025) for t in np.linspace(.2, 2.94, 9)]
    def sand(k): [k.box(m(1+i % 2), c, d) for i, (c, d) in enumerate((((0, -1.2, .15), (2.5, .15, .3)), ((1.2, 0, .15), (.15, 2.5, .3)), ((0, 1.2, .15), (2.5, .15, .3)), ((-1.2, 0, .15), (.15, 2.5, .3))))]
    def gazebo(k):
        a = [(1.5*math.cos(t), 1.5*math.sin(t)) for t in np.arange(6)*math.pi/3]; [k.tube(m(i), (x, y, 0), (x, y, 2.1), .05) for i, (x, y) in enumerate(a)]; k.lathe(P_('#7d93b5', .5, 'ds'), [(1.95, 2.05), (.02, 2.95)], k=6)
        for (x0, y0), (x1, y1) in zip(a[:5], a[1:]): k.tube(m(2), (x0, y0, .8), (x1, y1, .8), .03); k.tube(m(1), (x0, y0, .4), (x1, y1, .4), .03)
    kinds = [slide, swing, sand, arch, gazebo, swing]
    for p in shapely.get_parts(ground.C['play']):
        if p.geom_type != 'Polygon' or p.area < 40: continue
        q = p.buffer(-2.2); done = []
        for _ in range(60):
            if q.is_empty or len(done) >= min(8, max(2, p.area//60)): break
            x0, y0, x1, y1 = q.bounds; x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
            if q.contains(Point(x, y)) and all(math.hypot(x-a, y-b) > 5 for a, b in done): kinds[(len(done)+n) % 6](Kit(S, 'playgrounds', x, y, rng.uniform(0, 360))); done.append((x, y))
        n += len(done)
    for x, y, dx, dy in ground.GOALS:              # full-size goals on the school fields
        k = Kit(S, 'sport', x, y, math.degrees(math.atan2(dy, dx))-90); w = P_('#dcdcd8', .5); k.path(w, [(-3.66, 0, 0), (-3.66, 0, 2.44), (3.66, 0, 2.44), (3.66, 0, 0)], .06); [k.path(w, [(s*3.66, 0, 2.44), (s*3.66, -1.2, 0), (s*3.66, 0, 0)], .03) for s in (-1, 1)]
    for w in osm.W.values():                      # MAP: hockey rink boards
        if w.get('tags', {}).get('leisure') != 'ice_rink' or 'building' in w['tags'] or len(w['nodes']) < 4 or w['nodes'][0] != w['nodes'][-1]: continue
        r = Polygon(osm.pts(w))
        if not r.within(EXT): continue
        e = shapely.segmentize(r.buffer(-2).buffer(2).exterior, 1.5); v = np.array(e.coords)
        for i, (a, b) in enumerate(zip(v, v[1:])):
            za, zb = Z(*a), Z(*b)
            for h0, h1, c in ((0, .2, '#d9c02f'), (.2, 1.0, '#e6e6e2'), (1.0, 1.12, '#2f5fa8')): S.add('sport', P_(c, .5, 'ds'), [(*a, za+h0), (*b, zb+h0), (*b, zb+h1), (*a, za+h1)], [(0, 0), (1, 0), (1, 1), (0, 1)])
    print(f'play items {n}, goals {len(ground.GOALS)}')
def build(S): streets(S); fences(S); play(S)
