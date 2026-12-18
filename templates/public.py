"""Generic public, office and shop buildings (`public`), and small structures: substations, kiosks, verandas, garages (`small`)."""
import math, numpy as np, mapbox_earcut as earcut, shapely
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import unary_union
from geo import ring
import ground, district
from facade import Face, flat, levels, roof, hip
VERANDA = getattr(district.part('styles'), 'VERANDA', [])          # kindergarten yards: (x, y, radius, wall colours, roof colour)
PAVILIONS = bool(VERANDA) or 'apartment' in (district.opt('DEFAULT_LOOKS') or {})          # small nameless yard buildings are coloured play pavilions (Soviet kindergartens)
def sign(f, k, u, z, h, o):
    w = 4*h; i, j = k % 2, k//2; e = .004; a, b, c, d = i/2+e, (i+1)/2-e, (j+1)/8-e/2, j/8+e/2; f.box(('paint', '#d0d0ce'), u-w/2, u+w/2, z, z+h, o-.1, o+.12, front=False, bottom=True); f.q(('paint', '#d0d0ce'), [(u+w/2, z, o-.1), (u-w/2, z, o-.1), (u-w/2, z+h, o-.1), (u+w/2, z+h, o-.1)], [(0, 0), (1, 0), (1, 1), (0, 1)])          # back: seen over low roofs
    f.q(('signs', '#ffffff', .4), [(u-w/2, z, o+.12), (u+w/2, z, o+.12), (u+w/2, z+h, o+.12), (u-w/2, z+h, o+.12)], [(a, c), (b, c), (b, d), (a, d)])
def public(S, bid, tags, p, st, others):
    rng = np.random.default_rng(bid % 2**32); node = f"{st['kind']}_{st.get('num', bid)}"
    while node in S.nodes: node += '+'
    c = ring(p, .25); n = len(c); zb, zg = levels(p); z0 = zg+.45; kind = st['kind']; rings = [c]+[np.array(shapely.orient_polygons(Polygon(r)).exterior.coords)[:-1][::-1] for r in p.interiors]; long = max(range(n), key=lambda i: np.hypot(*(c[(i+1) % n]-c[i]))*(1 if not near(c[i], c[(i+1) % n], others) else .1)); order = sorted(range(n), key=lambda i: -front(c[i], c[(i+1) % n], others)); sg = list(st.get('signs', [])); todo = {}
    for i in order:
        l = float(np.hypot(*(c[(i+1) % n]-c[i]))); m = min(3, int(l/13)+1)
        if not sg or l < 7 or near(c[i], c[(i+1) % n], others): continue
        todo[i] = sg[:m]; sg = sg[m:]
    sg = list(st.get('signs', []))
    if kind in ('inst', 'office'): fh = 3.1 if kind == 'office' else 3.3; nfl = st['fl']; H = z0+nfl*fh+.9+(1.0 if kind == 'office' and st.get('ground') else 0)
    else: H = z0+st['h']
    for ri, rr in enumerate(rings):
        for i in range(len(rr)):
            a, b = rr[i], rr[(i+1) % len(rr)]
            if np.hypot(*(b-a)) < .05: continue
            f = Face(S, node, a, b, rng); l = f.L; hid = near(a, b, others)
            if kind in ('inst', 'office'):
                f.rect(('plinth', st.get('plinth', '#8f8b84')), 0, l, zb, z0); k = max(1, round(l/(3.0 if kind == 'office' else 3.15))); blank = l < 2.6; g0 = z0
                endw = st.get('ends') and l < 14 and ri == 0 and l > 5; tex = 'panel_tile_light' if st.get('wall2') == 'tile' else 'panel_plain_light'
                for fl in range(nfl):
                    h = fh+(1.0 if fl == 0 and st.get('ground') else 0); col = st['ends'] if st.get('ends') and (endw or blank) else st['top'] if st.get('top') and fl == nfl-1 else st['col']; m = (tex, col)
                    if fl == 0 and st.get('ground'):
                        f.rect(('paving', st['ground']), 0, l, g0, g0+h, 0, 3); kk = max(1, round(l/4.5))
                        if l > 4: [f.glaze('shopfront', (4, 2), (j+.12)*l/kk, (j+.88)*l/kk, g0+.4, g0+3.2, .04) for j in range(kk)]
                        if l > 14 and ri == 0 and sg and not hid: [sign(f, q, l*(.22+.56*e), g0+3.25, .82, .12) for e, q in enumerate(st['signs'][:2])]
                        g0 += h; continue
                    for j in range(k):
                        u0, u1 = j*l/k, (j+1)*l/k; q = (u0+u1)/2
                        if st.get('ground') and l > 20 and abs(j-k//2) <= 1 and j != k//2+(k % 2 == 0): f.glaze('curtainwall', (2, 2), u0+.1, u1-.1, g0, g0+h, .12, mat='#c9d2cc'); f.cell(m, u0, u1, g0, g0+h); continue
                        hh = None if blank or endw and j else (q-min(1.1, (u1-u0)/2-.35), q+min(1.1, (u1-u0)/2-.35), g0+.85, g0+(2.35 if kind == 'office' else 2.7)); hh = None if endw else hh
                        f.cell(m, u0, u1, g0, g0+h, hh)
                        if hh: f.window(*hh, 'win3' if kind == 'inst' else 'win2', (4, 4), ac=.02 if kind == 'inst' else .10)
                    g0 += h
                f.rect(('paint', st.get('par', st.get('top', st['col']))), 0, l, g0, H)
                if ri == 0 and i == long and not hid:         # main entrance
                    x = l/2; g = float(ground.H(*f.P(x, 0, 1)[:2]))+ground.KERB; f.box(('paint', '#b9bcbc'), x-2.6, x+2.6, g+3, g+3.25, 0, 2.6, bottom=True); [f.box(('paint', '#c9cbca'), x+s-.15, x+s+.15, g-.3, g+3, 2.2, 2.5) for s in (-2.3, 2.3)]; f.box(('concrete', '#b5b1a8'), x-2.8, x+2.8, g-.4, g+.2, 0, 3.0)
                    f.glaze('shopfront', (4, 2), x-1.4, x+1.4, g+.2, g+2.8, .05, 1)
                    if 'sign' in st: sign(f, st['sign'], x, g+3.4, 1.0, .1)
            else:
                f.rect(('plinth', '#77736c'), 0, l, zb, z0); bh = 1.1 if st['h'] < 9 else 1.4; gz = z0+min(3.1, st['h']-bh-.15)
                if hid or l < 3: f.rect(('paint', st['col']), 0, l, z0, H)
                else:
                    k = max(1, round(l/3.6))
                    for j in range(k):
                        u0, u1 = j*l/k, (j+1)*l/k; h = (u0+.22, u1-.22, z0+.12, gz); f.cell(('paint', st['col']), u0, u1, z0, gz+.1, h, 0, False); f.window(*h, 'shopfront', (4, 2), dep=.2, rev=st['col'], sill=False, ac=0)
                        if st.get('upper'):
                            for zz in np.arange(gz+1.4, H-3.2, 3.2): hh = ((u0+u1)/2-1.0, (u0+u1)/2+1.0, zz+.6, zz+2.2); f.cell(('paint', st['col']), u0, u1, zz, zz+3.2, hh, 0, False); f.window(*hh, 'win3', sill=False, ac=.03)
                    zt = gz+.1 if not st.get('upper') else gz+.1; f.rect(('paint', st['col']), 0, l, zt, H if not st.get('upper') else gz+1.4); st.get('upper') and f.rect(('paint', st['col']), 0, l, gz+1.4+3.2*len(np.arange(gz+1.4, H-3.2, 3.2)), H)
                    zs = gz+.15; cs = st.get('cols') or [st['band']]; kk = max(1, round(l/17)) if len(cs) > 1 else 1
                    for q in range(kk):
                        cc = ('paint', cs[(i+q) % len(cs)], .5); f.box(cc, q*l/kk, (q+1)*l/kk, zs, zs+bh, 0, .22, bottom=True)
                        if st.get('cwall'): f.rect(cc, q*l/kk, (q+1)*l/kk, zs+bh, H-.3, .03)
                    if ri == 0: [sign(f, q, l*(e+.5)/len(todo[i]), zs-.1, min(2.1 if l > 60 else 1.35, l/len(todo[i])/4.5), .3) for e, q in enumerate(todo.get(i, []))]
    if st.get('hip'): hip(S, node, p, H, st['hip'])
    else: roof(S, node, p if p.interiors else Polygon(c), c, H, st.get('band', '#9a9790') if kind == 'retail' else '#9a9790')
    if kind == 'inst' and p.area > 500: 
        for _ in range(4):
            q = p.representative_point() if _ == 0 else Point(*(np.array(p.centroid.coords[0])+rng.normal(0, 9, 2)))
            if p.buffer(-2).contains(q): v = ring(q.buffer(.9, cap_style=3), .05); [Face(S, node, a, b, rng).rect(('concrete', '#a9a59c'), 0, 1.8, H-.4, H+.9) for a, b in zip(v, np.roll(v, -1, 0))]; flat(S, node, Polygon(v), H+.9, ('concrete', '#8f8b83'))
    S.extras[node] = dict(osm_id=bid, number=st.get('num', ''), name=tags.get('name', ''))
MAINU = unary_union([g for _, _, g in ground.MAINL])
def front(a, b, others):
    """street-frontage score of an edge"""
    d = b-a; L = np.hypot(*d); m = (a+b)/2; n = np.array([d[1], -d[0]])/max(L, 1e-6); return 0 if near(a, b, others) else L/(1+MAINU.distance(Point(m+n*8))/15)
def near(a, b, others):
    m = (np.asarray(a)+b)/2; d = (np.asarray(b)-a)/max(np.hypot(*(np.asarray(b)-a)), 1e-6); q = Point(m[0]+d[1]*.6, m[1]-d[0]*.6); return any(o.contains(q) for o, h in others)
def small(S, bid, tags, p, others, outside):
    """substations, kiosks, kindergarten verandas, garages"""
    rng = np.random.default_rng(bid % 2**32); node = 'context' if outside else 'small_buildings'; c = ring(p, .15); zb, zg = levels(p); z0 = zg; nm = tags.get('name', ''); a = p.area; sub = tags.get('power') or 'ТП' in nm or 'ЦТП' in nm or nm == 'РП' or tags.get('building') == 'industrial'
    canopy = tags.get('building') in ('roof', 'gazebo', 'pavilion'); veranda = (PAVILIONS or canopy) and not outside and not tags.get('shop') and not sub and 18 < a < 95 and len(tags) <= 2; shop = tags.get('shop') or tags.get('name') == 'Роспечать'; nl = int(float(tags.get('building:levels', 0) or 0)) or (2 if outside and a > 150 else 1)
    vw, vr = next(((w[bid % len(w)], r) for x, y, R, w, r in sorted(VERANDA, key=lambda q: math.hypot(p.centroid.x-q[0], p.centroid.y-q[1])) if math.hypot(p.centroid.x-x, p.centroid.y-y) < R), (None, None)) if veranda else (None, None)
    H = z0+(4.6 if 'ЦТП' in nm else 3.4 if sub else 2.7 if veranda or shop else nl*3+.6); wall = ('concrete', '#dcae98') if 'ЦТП' in nm else ('brick', '#c4ae92') if sub else ('corrugated', vw) if vw else ('corrugated', '#8b8a84' if not PAVILIONS else ['#5f8a64', '#6f8ba6', '#b39a78', '#9ab0a8'][bid % 4]) if veranda else ('corrugated', ['#3f74b8', '#c4433a', '#d9d6cc'][bid % 3]) if shop else ('concrete', ['#d5cdbf', '#c9b7a0', '#bfc3c4'][bid % 3])
    edges = [(c[i], c[(i+1) % len(c)]) for i in range(len(c))]; lg = max(range(len(c)), key=lambda i: math.dist(*edges[i]))
    for i, (q, r) in enumerate(edges):
        f = Face(S, node, q, r, rng); l = f.L
        if veranda and i == lg: f.rect(wall, 0, l, zb, z0+.8); f.rect(('paint', '#4a4640'), 0, l, z0+.8, H, -.6); [f.q(('paint', '#4a4640'), q_, [(0, 0), (.3, 0), (.3, 1), (0, 1)]) for q_ in ([(0, z0+.8, 0), (0, z0+.8, -.6), (0, H, -.6), (0, H, 0)], [(l, z0+.8, -.6), (l, z0+.8, 0), (l, H, 0), (l, H, -.6)])]; [f.box(('paint', '#e6e2d8'), u-.06, u+.06, z0, H, -.1, .05) for u in (.1, l/2, l-.1)]; continue
        if not (sub or veranda or shop) and l > 3:
            k = max(1, round(l/3.4)); f.rect(('plinth', '#8f8b84'), 0, l, zb, z0+.3)
            for j in range(k):
                for fl in range(nl): z = z0+.3+fl*3; m = (j+.5)*l/k; h = (m-.75, m+.75, z+.8, z+2.2); f.cell(wall, j*l/k, (j+1)*l/k, z, z+3, h, 0, False); f.window(*h)
            f.rect(wall, 0, l, z0+.3+nl*3, H); continue
        f.rect(wall, 0, l, zb, H, 0, 2.0)
        if i == lg and sub: [f.rect(('paint', '#2f5fa8', .5), u-.9, u+.9, z0+.1, z0+2.4, .04) for u in np.arange(1.8, l-1, 3.6)]
        if i == lg and shop: f.glaze('shopfront', (4, 2), .25, l-.25, z0+.9, z0+2.2, .04)
    if veranda: hip(S, node, p, H, vr or ('#5d6064' if not PAVILIONS else ['#8d3a34', '#6e7f52', '#4d6fa0'][bid % 3]), .3)
    else: roof(S, node, Polygon(c), c, H, '#8a867e')
