"""Facade and roof primitives.  Facade space: u along the wall (left->right seen from outside), z up, o outwards."""
import math, numpy as np, mapbox_earcut as earcut, shapely
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import unary_union
from geo import cross2
import ground
class Face:
    def __init__(s, S, node, A, B, rng):
        s.S, s.node, s.rng = S, node, rng; s.A = np.array(A[:2], float); d = np.array(B[:2], float)-s.A; s.L = float(np.hypot(*d)); s.d = d/s.L; s.n = np.array([s.d[1], -s.d[0]])
    def P(s, u, z, o=0): p = s.A+s.d*u+s.n*o; return (p[0], p[1], z)
    def q(s, mat, pts, uv): s.S.add(s.node, mat, [s.P(*p) for p in pts], uv)
    def rect(s, mat, u0, u1, z0, z1, o=0, sc=3., uv=None):
        if u1-u0 < .01 or z1-z0 < .01: return
        uv = uv or [(u0/sc, z0/sc), (u1/sc, z0/sc), (u1/sc, z1/sc), (u0/sc, z1/sc)]; s.q(mat, [(u0, z0, o), (u1, z0, o), (u1, z1, o), (u0, z1, o)], uv)
    def cell(s, mat, u0, u1, z0, z1, hole=None, o=0, atlas=True, sc=3., patch=None):
        """wall panel [u0,u1]x[z0,z1] with optional hole; panel-atlas UVs (joints land on the panel edges)"""
        if atlas:
            i, j, f = s.rng.integers(2), s.rng.integers(2), s.rng.integers(2); m = .0015
            def U(u, z): a = (u-u0)/(u1-u0); a = 1-a if f else a; return ((i+m+a*(1-2*m))/2, (j+m+(1-(z-z0)/(z1-z0))*(1-2*m))/2)
        else: U = lambda u, z: (u/sc, -z/sc)
        def r(a, b, c, d, mat=mat):
            if b-a > .005 and d-c > .005: s.q(mat, [(a, c, o), (b, c, o), (b, d, o), (a, d, o)], [U(a, c), U(b, c), U(b, d), U(a, d)])
        if not hole: return r(u0, u1, z0, z1)
        a, b, c, d = hole
        if patch:                                # coloured mosaic band between neighbouring windows
            for x, y in ((u0, a), (b, u1)): r(x, y, z0, c); r(x, y, c, d, patch); r(x, y, d, z1)
        else: r(u0, a, z0, z1); r(b, u1, z0, z1)
        r(a, b, z0, c); r(a, b, d, z1)
    def glaze(s, name, grid, u0, u1, z0, z1, o, k=None, mat='#ffffff'):
        nx, ny = grid; k = s.rng.integers(nx*ny) if k is None else k; i, j = k % nx, k//nx; e = .002
        a, b, c, d = (i+e)/nx, (i+1-e)/nx, (j+1-e)/ny, (j+e)/ny; s.q((name, mat), [(u0, z0, o), (u1, z0, o), (u1, z1, o), (u0, z1, o)], [(a, c), (b, c), (b, d), (a, d)])
    def window(s, u0, u1, z0, z1, name='win2', grid=(4, 4), o=0, dep=.14, rev='#cfcdc8', sill=True, ac=.06):
        m = ('paint', rev); t = [(0, 0), (.1, 0), (.1, 1), (0, 1)]; i = o-dep
        s.q(m, [(u0, z0, o), (u0, z0, i), (u0, z1, i), (u0, z1, o)], t); s.q(m, [(u1, z0, i), (u1, z0, o), (u1, z1, o), (u1, z1, i)], t)
        s.q(m, [(u0, z1, i), (u1, z1, i), (u1, z1, o), (u0, z1, o)], t); s.glaze(name, grid, u0, u1, z0, z1, i)
        s.q(m, [(u0, z0, o), (u1, z0, o), (u1, z0, i), (u0, z0, i)], t)
        if sill: s.box(('paint', '#b9bab8', .5), u0-.04, u1+.04, z0-.05, z0, o, o+.07, bottom=True)
        if s.rng.random() < ac:
            a = u1+.15 if s.rng.random() < .5 else u0-.95; z = z0-.1-s.rng.random()*.4
            if a >= .08 and a+.8 <= s.L-.08:
                s.box(('paint', '#dcdcd8', .6), a, a+.8, z, z+.55, o, o+.3, front=False, bottom=True, back=True)
                s.q(('ac', '#ffffff'), [(a, z, o+.3), (a+.8, z, o+.3), (a+.8, z+.55, o+.3), (a, z+.55, o+.3)], [(0, 1), (1, 1), (1, 0), (0, 0)])
    def box(s, mat, u0, u1, z0, z1, o0, o1, front=True, bottom=False, top=True, sides=True, back=False, sc=3.):
        if front: s.rect(mat, u0, u1, z0, z1, o1, sc)
        if back: s.q(mat, [(u1, z0, o0), (u0, z0, o0), (u0, z1, o0), (u1, z1, o0)], [(u1/sc, z0/sc), (u0/sc, z0/sc), (u0/sc, z1/sc), (u1/sc, z1/sc)])
        if sides:
            for u, a, b in ((u0, o0, o1), (u1, o1, o0)): s.q(mat, [(u, z0, a), (u, z0, b), (u, z1, b), (u, z1, a)], [(a/sc, z0/sc), (b/sc, z0/sc), (b/sc, z1/sc), (a/sc, z1/sc)])
        if top: s.q(mat, [(u0, z1, o1), (u1, z1, o1), (u1, z1, o0), (u0, z1, o0)], [(u0/sc, o1/sc), (u1/sc, o1/sc), (u1/sc, o0/sc), (u0/sc, o0/sc)])
        if bottom: s.q(mat, [(u0, z0, o0), (u1, z0, o0), (u1, z0, o1), (u0, z0, o1)], [(u0/sc, o0/sc), (u1/sc, o0/sc), (u1/sc, o1/sc), (u0/sc, o1/sc)])
def flat(S, node, p, z, mat, sc=6., up=True):
    for g in getattr(p, 'geoms', [p]):
        g = shapely.orient_polygons(g); rs = [np.array(r.coords)[:-1] for r in [g.exterior, *g.interiors]]; v = np.vstack(rs); t = earcut.triangulate_float64(v, np.cumsum([len(r) for r in rs]).astype('u4')).reshape(-1, 3)
        cr = cross2(v[t[:, 1]]-v[t[:, 0]], v[t[:, 2]]-v[t[:, 0]]); w = (cr < 0) == up; t[w] = t[w][:, ::-1]; S.add(node, mat, np.column_stack([v, np.full(len(v), z)]), v/sc, t)
def levels(p):
    c = np.array(shapely.segmentize(p.exterior, 4).coords); z = ground.H(*c.T); return float(z.min())-.4, float(z.max())+ground.KERB
def roof(S, node, p, c, z, trim, par=.35, over=.08):
    flat(S, node, p, z-par, ('bitumen', '#c8c6c2'))
    for a, b in zip(c, np.roll(c, -1, 0)):
        f = Face(S, node, a, b, None); m = ('paint', trim, .7); f.rect(m, -over, f.L+over, z-.28, z+.04, over)
        f.q(m, [(-over, z+.04, over), (f.L+over, z+.04, over), (f.L, z+.04, -.28), (0, z+.04, -.28)], [(0, 0), (1, 0), (1, 1), (0, 1)])
        f.q(m, [(f.L, z-par, -.28), (0, z-par, -.28), (0, z+.04, -.28), (f.L, z+.04, -.28)], [(0, 0), (1, 0), (1, 1), (0, 1)])
        f.q(m, [(-over, z-.28, 0), (f.L+over, z-.28, 0), (f.L+over, z-.28, over), (-over, z-.28, over)], [(0, 0), (1, 0), (1, 1), (0, 1)])
        f.q(m, [(0, z-.28, 0), (-over, z-.28, over), (-over, z+.04, over), (0, z+.04, 0)], [(0, 0), (.1, 0), (.1, .3), (0, .3)])
        f.q(m, [(f.L+over, z-.28, over), (f.L, z-.28, 0), (f.L, z+.04, 0), (f.L+over, z+.04, over)], [(0, 0), (.1, 0), (.1, .3), (0, .3)])
def hip(S, node, p, z, col, k=.45):
    r = p.minimum_rotated_rectangle.buffer(.5, join_style=2); c = np.array(shapely.orient_polygons(r).exterior.coords)[:-1]; L = [np.hypot(*(c[(i+1) % 4]-c[i])) for i in range(4)]; c = np.roll(c, -int(L[1] > L[0]), 0); w = min(L); d = (c[1]-c[0])/max(L); m0, m1 = (c[0]+c[3])/2+d*w/2*.9, (c[1]+c[2])/2-d*w/2*.9; h = z+w/2*k
    A = [(*q, z) for q in c]; M0, M1 = (*m0, h), (*m1, h); m = ('corrugated', col, .6); s = w/4
    S.add(node, m, [A[0], A[1], M1, M0, A[2], A[3], M0, M1], [(0, 0), (max(L)/2, 0), (max(L)/2-s, s), (s, s)]*2); S.add(node, m, [A[1], A[2], M1, A[3], A[0], M0], [(0, 0), (w/2, 0), (w/4, s)]*2, [[0, 1, 2], [3, 4, 5]]); flat(S, node, r, z, ('paint', '#8d8378'), up=False)
