"""Buildings made of stacked prisms: wings of different height, open porches, entrance details.  Register looks in ST, then call prism()."""
import math, numpy as np, mapbox_earcut as earcut, shapely
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import unary_union
import ground, district
from facade import Face, flat, roof, levels
from geo import *
from features import Kit, P_
CELLS = getattr(district.part('signage'), 'CELLS', {})          # poster atlas: cell -> pixel box
def cell_box(c): return CELLS.get(c) or (1024*((c-6) % 2), 1024+170*((c-6)//2), 1024*((c-6) % 2)+1024, 1194+170*((c-6)//2))          # 6+ = text banners
ST = {}  # name -> look. bay = window group pitch; win = (count, width, height, sill); pier = colour between windows; line = thin vertical joints; top = roof band; ends = corner strips
def prism(S, node, rng, poly, zs, st, parts, zb, zg, blank=lambda az, L: False, cap=True, plinth=True):
    """one storey stack: zs = floor boundaries; parts = [(polygon, z0, z1)] of the whole school, used to hide shared walls"""
    q = ST[st]; top = zs[-1]; P = shapely.orient_polygons(poly); rings = [ring(P, .12)]+[np.array(r.coords)[:-1] for r in P.interiors]; oth = [(g, a, b) for g, a, b in parts if g is not poly]
    tc, th, tl = q['top'] if cap else ('#ffffff', 0, None)
    for c in rings:
        for a, b in zip(c, np.roll(c, -1, 0)):
            if np.hypot(*(b-a)) < .05: continue
            f = Face(S, node, a, b, rng); L = f.L; az = math.degrees(math.atan2(f.n[0], f.n[1])) % 360; k = max(1, round(L/q['bay'])); w = L/k
            hid = lambda u, z0, z1: any(g.contains(Point(f.P(u, 0, .25)[:2])) and a_ <= z0+.2 and b_ >= z1-.2 for g, a_, b_ in oth)
            def vis(u0, u1, z0, z1):             # visible stretches of [u0, u1]: a wall half against a neighbouring wing must not leave a gap
                n_ = max(1, int(math.ceil((u1-u0)/.1))); s_ = (u1-u0)/n_; ok = [not hid(u0+(i+.5)*s_, z0, z1) for i in range(n_)]; out = []
                for i, v in enumerate(ok):
                    if v and (not out or out[-1][1] < u0+i*s_-1e-9): out.append([u0+i*s_, u0+(i+1)*s_])
                    elif v: out[-1][1] = u0+(i+1)*s_
                return [(max(u0, a_-s_), min(u1, b_+s_)) for a_, b_ in out]          # overlap one step into the hidden part: no sliver at the seam
            sub = np.linspace(0, L, max(2, int(L/2)+1)); e = q.get('ends') if L > 12 else None; bl = blank(az, L) if blank.__code__.co_argcount == 2 else blank(az, L, f); solid = L < 2.6 or bl is True; wl = q.get('endwall', q['wall']) if bl is True else q['wall']
            if plinth: [f.rect(('plinth', q['plinth']), x, y, zb, zs[0], 0) for x, y in vis(0, L, zb, zs[0])]
            for fl, (z, z1) in enumerate(zip(zs, zs[1:])):
                wf = q['walls'][min(fl, len(q['walls'])-1)] if 'walls' in q and bl is not True else wl; n, ww, wh, sl = q['win']; at = 'win4w'
                if 'tall' in q and fl == 1: ww, wh, sl = q['tall']; n = 1; at = 'wingrid'
                for j in range(k):
                    u0, u1 = j*w, (j+1)*w
                    if hid((u0+u1)/2, z, z1): [f.cell(wf, x, y, z, z1, atlas=False) for x, y in vis(u0, u1, z, z1)]; continue
                    inend = e and (u0 < .1 or u1 > L-.1); cw = (u1-u0)/n
                    for i in range(n):
                        x0, x1 = u0+i*cw, u0+(i+1)*cw; m = (x0+x1)/2; hw = min(ww/2, cw/2-.18)
                        if n == 2: m += (.5-i)*(cw-2*hw-.12)*.8
                        mid = bl == 'mid'; hw = min(hw, .85) if mid else hw; h = None if solid or (mid and not (j == k//2 and i == 0)) or hw < .45 or (z1-z) < sl+wh+.15 else (m-hw, m+hw, z+sl, z+sl+wh)
                        f.cell(wf, x0, x1, z, z1, h, atlas=True, patch=('paint', q['pier']) if q['pier'] and not mid else None); h and f.window(*h, at, (4, 2), ac=0 if at == 'wingrid' else .03, rev='#e8e6e0')
                    if q['line'] and L > 5: f.box(('paint', q['line']), u0-.07, u0+.07, z, z1, 0, .05, top=False)
                if e: [f.box(('panel_plain_light', e[0]), x, y, z, z1, 0, .10, top=False) for x, y in ((0, min(e[1], w*.14+.3)), (L-min(e[1], w*.14+.3), L)) if not hid((x+y)/2, z, z1)]
            if cap: [(f.rect(('panel_plain_light', tc), x, y, top, top+th), tl and f.box(('paint', tl), x, y, top+th-.16, top+th, 0, .05, top=False)) for x, y in vis(0, L, top, top+th)]
    if cap: roof(S, node, Polygon(rings[0], [r for r in rings[1:]]), rings[0], top+th, '#6f6a64', par=.28, over=.05)
def poster(f, cell, u0, u1, z0, z1, o):
    a, b, c, d = cell_box(cell); a, b, c, d = [(v+(3 if i < 2 else -3))/2048 for i, v in enumerate((a, b, c, d))]
    f.box(P_('#d9dcde'), u0-.04, u1+.04, z0-.04, z1+.04, o-.06, o-.003, bottom=True, back=True)
    f.q(('posters', '#ffffff', .6), [(u0, z0, o), (u1, z0, o), (u1, z1, o), (u0, z1, o)], [(a, d), (c, d), (c, b), (a, b)])
def flag(f, u, z, o=0., roof_=False):
    m = P_('#c9cbcd', .4); p0 = np.array([u, z, o]); p1 = p0+([0, 2.6, 0] if roof_ else [.25, 1.2, 1.1]); q = lambda a: f.P(a[0], a[1], a[2])
    e = np.array([.03, 0, 0]); f.q(('paint', '#c9cbcd', .4, 'ds'), [tuple(p0-e), tuple(p0+e), tuple(p1+e), tuple(p1-e)], [(0, 0), (1, 0), (1, 1), (0, 1)])
    for i, c in enumerate(('#eef0f2', '#2b4fa2', '#c2272d')): a, b = p1-np.array([0, .25*i, 0]), p1-np.array([0, .25*(i+1), 0]); r = np.array([1.15, -.1, .12]); f.q(('paint', c, .8, 'ds'), [tuple(b), tuple(b+r), tuple(a+r), tuple(a)], [(0, 0), (1, 0), (1, 1), (0, 1)])
def steps(f, u0, u1, zt, o0, n, rise=.15, run=.32, mat=('concrete', '#b4afa5')):
    for i in range(n):
        z, a, b = zt-(i+1)*rise, o0+i*run, o0+(i+1)*run; f.box(mat, u0, u1, zt-n*rise-1.2, z, a, b, back=True); f.rect(('concrete', '#77726a'), u0, u1, z-rise+.02, z-.035, b+.004)          # darker risers so treads read
def rail(f, pts, c='#8d9296'):
    """pts [(u,z,o)] hand rail with posts"""
    k = Kit(f.S, f.node, 0, 0, 0, 0); m = P_(c, .4); W = [np.array(f.P(*p)) for p in pts]
    for a, b in zip(W, W[1:]):
        k.tube(m, a+[0, 0, .95], b+[0, 0, .95], .025, k=5); k.tube(m, a+[0, 0, .5], b+[0, 0, .5], .018, k=4); n = max(1, round(np.linalg.norm(b-a)/1.4))
        for t in np.linspace(0, 1, n+1): p = a+(b-a)*t; k.tube(m, p, p+[0, 0, .95], .02, k=5)
def col(f, u, o, z0, z1, c, w=.4): f.box(P_(c), u-w/2, u+w/2, z0, z1, o-w/2, o+w/2, bottom=True, back=True)
def doors(f, u0, u1, z, h, n, o=.04, c='#eceae4'):
    f.rect(P_(c), u0, u1, z, z+h, o); w = (u1-u0)/n
    for i in range(n): f.glaze('win2', (4, 4), u0+i*w+.06, u0+(i+1)*w-.06, z+.25, z+h-.08, o+.02, k=9 if i % 2 else 2)
def base(p): zb, zg = levels(p); return zb, zg
