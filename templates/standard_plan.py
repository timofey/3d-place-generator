"""Standard Soviet two-storey public building: four 12 x 13 m blocks round a core with light wells (kindergartens, clinics, offices).
Shared and assumed: storey height, window rhythm, side vestibules.  Districts add colours, main entrance, signs and murals."""
import math, numpy as np, mapbox_earcut as earcut, shapely
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import unary_union
import ground; from ground import osm, KERB
from facade import Face
from features import Kit, P_
from volumes import prism, ST, poster, steps, rail, doors, base, col
from geo import *
FH = 3.3
def S_(wall, pier=None, plinth='#8f8b84', tex='panel_plain_light', top=None, trim='#b9b6ae', **k): return dict(wall=(tex, wall), bay=3.2, win=(1, 2.15, 1.75, .85), pier=pier, line=None, top=(top or wall, .75, trim), plinth=plinth, **k)
def shape(f, mat, poly, o, sc=2.0, back=False):
    """planar polygon in facade coordinates (u, z); back=True faces into the building"""
    poly = shapely.orient_polygons(poly); rs = [np.array(r.coords)[:-1] for r in [poly.exterior, *poly.interiors]]; v = np.vstack(rs); t = earcut.triangulate_float64(v, np.cumsum([len(r) for r in rs]).astype('u4')).reshape(-1, 3); cr = cross2(v[t[:, 1]]-v[t[:, 0]], v[t[:, 2]]-v[t[:, 0]]); t[cr < 0] = t[cr < 0][:, ::-1]
    if back: t = t[:, ::-1]
    f.S.add(f.node, mat, [f.P(u, z, o) for u, z in v], v/sc, t)
def face(S, node, v, e): return Face(S, node, v[e % len(v)], v[(e+1) % len(v)], np.random.default_rng(e))
def porch(f, z0, zg, sign, canopy='#8c3438', doors_c='#eceae4', w=6.0):
    """common main entrance: landing, steps, two double doors, canopy, name banner"""
    m = f.L/2; w = min(w, f.L-.4); zp = z0+.05; f.box(('concrete', '#aaa59b'), m-w/2, m+w/2, zg-.6, zp, 0, 2.2); steps(f, m-w/2+.3, m+w/2-.3, zp, 2.2, max(2, int(math.ceil((zp-zg)/.15))))
    for s in (-1, 1): doors(f, m+s*w*.24-.95, m+s*w*.24+.95, zp, 2.45, 2, .10, doors_c)
    f.box(P_(canopy), m-w/2-.1, m+w/2+.1, zp+2.75, zp+2.95, 0, 2.4, bottom=True); f.box(P_(canopy), m-w/2-.1, m+w/2+.1, zp+2.95, zp+3.3, 2.3, 2.4); [col(f, m+s*(w/2-.15), 2.2, zp, zp+2.75, '#cfccc4', .14) for s in (-1, 1)]
    sign is not None and poster(f, sign, m-2.1, m+2.1, zp+3.0, zp+3.7, 2.50); [rail(f, [(m+s*(w/2-.1), zp, .2), (m+s*(w/2-.1), zp, 2.1)]) for s in (-1, 1)]
def vestibules(S, node, v, z0, zg, main, c, n=4):
    """small projecting side entrances of the group rooms (assumed positions)"""
    k = [e for e in range(len(v)) if np.hypot(*(v[(e+1) % len(v)]-v[e])) > 11.5 and e not in main]
    for e in k[1::max(1, len(k)//n)][:n]:
        f = face(S, node, v, e); u = f.L*.5; f.box(P_(c), u-1.2, u+1.2, zg-.5, z0+2.7, 0, 1.5); f.box(P_('#8f9496'), u-1.35, u+1.35, z0+2.7, z0+2.85, 0, 1.75, bottom=True); doors(f, u-.5, u+.5, z0, 2.1, 1, 1.52); f.box(('concrete', '#aaa59b'), u-1.0, u+1.0, zg-.5, z0, 1.5, 2.5)
def firestair(f, u, z1, zg, c='#a03a33'):
    k = Kit(f.S, f.node, 0, 0, 0, 0); m = P_(c, .5); n = 12; f.box(m, u-.5, u+.5, z1-.08, z1, 0, 1.1, bottom=True)
    for i in range(n): z = z1-(i+1)*(z1-zg)/(n+1); f.box(m, u-.45, u+.45, z-.04, z, 1.1+i*.36, 1.42+i*.36, bottom=True)
    for s in (-.48, .48): a, b = np.array(f.P(u+s, z1, 1.1)), np.array(f.P(u+s, zg, 1.1+n*.36+.2)); k.tube(m, a, b, .04, k=5); k.tube(m, a+[0, 0, 1], b+[0, 0, 1], .025, k=5); [k.tube(m, a+(b-a)*t, a+(b-a)*t+[0, 0, 1], .02, k=4) for t in np.linspace(0, 1, 6)]
def wells(p, v, cuts, s=5.6):
    """light wells missing from the OSM outline: (edge, fraction)"""
    g = []
    for e, t in cuts: f = face(None, '', v, e); a = f.L*t; g.append(Polygon([f.P(a-s/2, 0, .2)[:2], f.P(a+s/2, 0, .2)[:2], f.P(a+s/2, 0, -s)[:2], f.P(a-s/2, 0, -s)[:2]]))
    return max(shapely.get_parts(p.difference(unary_union(g))), key=lambda q: q.area) if g else p
def block(S, node, p, st, rise=.75, blank=lambda az, L: False, n=2):
    zb, zg = base(p); z0 = zg+rise; zs = [z0+i*FH for i in range(n+1)]; prism(S, node, np.random.default_rng(7), p, zs, st, [(p, zb, zs[-1]+.75)], zb, zg, blank); return z0, zg
def extras(S, node, i, num, name): S.extras[node] = dict(osm_id=i, number=num, name=name, storeys=2)
def yards(S):
    """one sandbox and one play item in front of every veranda (assumed layout)"""
    from public import VERANDA
    rng = np.random.default_rng(9); C_ = ['#d63a2f', '#e8b92a', '#2f6fc4', '#3f9c4a']; hard = unary_union([ground.yard, ground.main, ground.C['walk'], ground.blds]).buffer(1.5); n = 0
    for i, t, p in osm.buildings(45):
        if not 18 < p.area < 95 or len(t) > 2: continue
        c = np.array(p.centroid.coords[0]); w = min(VERANDA, key=lambda q: math.hypot(c[0]-q[0], c[1]-q[1])); d = np.array(w[:2])-c; L = np.hypot(*d)
        if L > w[2]: continue
        d /= L; s = np.array([-d[1], d[0]]); yaw = math.degrees(math.atan2(d[1], d[0]))
        for j, (a, b) in enumerate(((7.5, -2.5), (8.5, 2.8))):
            x, y = c+d*a+s*b
            if hard.contains(Point(x, y)): continue
            k = Kit(S, 'playgrounds', x, y, yaw); n += 1; m = lambda q: P_(C_[(n+q) % 4], .5)
            if j == 0:                            # sandbox with a mushroom roof
                [k.box(m(e % 2), q, r) for e, (q, r) in enumerate((((0, -1, .14), (2.1, .12, .28)), ((1, 0, .14), (.12, 2.1, .28)), ((0, 1, .14), (2.1, .12, .28)), ((-1, 0, .14), (.12, 2.1, .28))))]; k.box(('soil', '#f3dfb8'), (0, 0, .1), (1.9, 1.9, .16)); k.tube(P_('#e6e4de'), (0, 0, 0), (0, 0, 1.9), .05); k.lathe(P_('#d63a2f', .5, 'ds'), [(1.05, 1.8), (.02, 2.3)], k=12)
            elif n % 3 == 0: [k.path(m(q), [(1.1*math.cos(t_), o, 1.4*math.sin(t_)) for t_ in np.linspace(0, math.pi, 8)], .03) for q, o in ((0, -.3), (1, .3))]; [k.tube(m(2), (1.1*math.cos(t_), -.3, 1.4*math.sin(t_)), (1.1*math.cos(t_), .3, 1.4*math.sin(t_)), .02) for t_ in np.linspace(.3, 2.84, 7)]
            elif n % 3 == 1:                      # little steam engine
                k.box(m(0), (-.2, 0, .55), (1.3, .8, .5)); k.tube(m(1), (.45, 0, .65), (1.2, 0, .65), .3, k=12, caps=True); k.box(m(2), (-.6, 0, 1.2), (.6, .85, .8)); k.box(m(3), (-.6, 0, 1.65), (.8, 1.0, .08)); k.tube(m(3), (.95, 0, .9), (.95, 0, 1.35), .08); [k.tube(P_('#26282a'), (u, o-.05, .22), (u, o+.05, .22), .22, k=10, caps=True) for u in (-.6, .1, .8) for o in (-.45, .45)]
            else: k.box(m(0), (0, 0, .62), (2.2, .2, .06)); k.tube(P_('#777777'), (0, 0, 0), (0, 0, .6), .06); [k.tube(m(1), (u, -.15, .9), (u, .15, .9), .02) for u in (-.8, .8)]
    return n
