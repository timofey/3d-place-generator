"""Find tree crowns on the satellite mosaic -> data/trees.json [[x, y, crown_radius, height, kind]], overlay -> data/trees_check.jpg
The image leans: an object of height h is displaced by h*LEAN (config.TREES['lean'], measured on roofs), so crowns are moved back to their trunks."""
import json, math, numpy as np, shapely, shapely.affinity
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, maximum_filter, distance_transform_edt, binary_opening
from scipy.spatial import cKDTree
from shapely.ops import unary_union
import ground, district; from ground import C, EXT, osm, street
from geo import *
TR = district.opt('TREES', {}); LEAN = np.array(TR.get('lean', (0, 0))); rng = np.random.default_rng(42)
im = np.asarray(Image.open(f'{DIR}/data/sat.jpg'), float)/255; W, S, E, N = ground.R['sat']; h, w = im.shape[:2]; PX = (E-W)/w
r, g, b = [gaussian_filter(im[..., k], 1.0) for k in range(3)]; lum = (r+g+b)/3; exg = (2*g-r-b)/np.maximum(lum, .05)
# building walls+roofs as they appear in the leaning image; shadows are told apart by colour (bluish: g-b small)
from stylebook import looks; APT, TOWER, _ = looks(osm)
def swept(p, hh): q = [p]+[shapely.affinity.translate(p, *(LEAN*hh*k)) for k in (.25, .5, .75, 1)]; return unary_union(q).buffer(.8)
vis = Image.new('1', (w, h)); dv = ImageDraw.Draw(vis)
for i, _, p in osm.buildings(60):
    for q in shapely.get_parts(swept(p, 28 if i in APT else 42 if i in TOWER else 8)): dv.polygon([((x-W)/PX, (N-y)/PX) for x, y in q.exterior.coords], fill=1)
built = np.asarray(vis)
mask = binary_opening((exg > .13) & (g > r*1.02) & (g-b > .05) & (lum > TR.get('min_lum', .17)) & (lum < .47) & ~built, iterations=1)
def px(x, y): return (np.asarray(x)-W)/PX, (N-np.asarray(y))/PX
d = distance_transform_edt(mask)*PX; score = gaussian_filter(d, 1.6)+gaussian_filter(exg, 2)*.5; pk = (maximum_filter(score, size=9) == score) & (d > .7)
jy, ix = np.nonzero(pk); X, Y = W+(ix+.5)*PX, N-(jy+.5)*PX; D = d[jy, ix]; L = gaussian_filter(lum, 2)[jy, ix]; G = (g-b)[jy, ix]
o = np.argsort(-D); X, Y, D, L, G = X[o], Y[o], D[o], L[o], G[o]
keep = []; t = cKDTree(np.column_stack([X, Y])); dead = np.zeros(len(X), bool)          # non-maximum suppression
for i in range(len(X)):
    if dead[i]: continue
    keep.append(i); dead[t.query_ball_point((X[i], Y[i]), max(3.1, min(D[i], 4)*1.2))] = True
X, Y, D, L, G = [a[keep] for a in (X, Y, D, L, G)]
P = np.column_stack([X, Y]); pre = shapely.contains_xy(EXT.buffer(8), *P.T); P, D, L, G = P[pre], D[pre], L[pre], G[pre]
# tall trees throw a long shadow NNW (tower shadows: ~1 m per metre of height): look for dark, non-green pixels 9-15 m from the trunk
SH = np.array(TR.get('shadow', (-.41, .91))); dark = (lum < .37) & (g-b < .085)
def tall(p):
    q = p-LEAN*6+np.arange(9, 15.5, 1)[:, None]*SH; u, v = px(*q.T); u = np.clip(u.astype(int), 0, w-1); v = np.clip(v.astype(int), 0, h-1); return dark[v, u].mean() > .5 or (mask[v, u].mean() > .7 and lum[v, u].mean() < .36)
TALL = np.array([tall(p) for p in P]); print('tall', TALL.mean().round(2))
# kind: rows near poplar streets -> Lombardy poplar; otherwise by linearity, park membership and crown size
T = cKDTree(P); big, pob = [unary_union([q for _, t_, q in ground.MAINL if street(t_, 'trees') == k]) for k in ('poplar', 'maple')]; pk_ = unary_union([Polygon(osm.pts(osm.W[i])).buffer(4) for i in TR.get('parks', [])]); far = lambda g, p: g.distance(p) if not g.is_empty else 1e9
out = []
nogo = unary_union([*[ground.approach(*q).buffer(5) for q in ground.APPROACH], *[Point(x, y).buffer(r_) for x, y, r_ in TR.get('clear', [])], ground.blds.buffer(1.6), ground.main.buffer(.8), ground.yard.buffer(.3), ground.inner_, *[C[k] for k, m in ground.MATS.items() if k in C and m[0][0] != 'grass'], C['walk'].buffer(-.15), C['worn'].buffer(-.1)]); shapely.prepare(nogo)
wood_u = Polygon()
if TR.get('osm_woods', False):
    from shapely.ops import polygonize as _polygonize
    _wps = [Polygon(osm.pts(w)).buffer(0) for w in osm.W.values()
            if (w.get('tags', {}).get('natural') == 'wood' or w.get('tags', {}).get('landuse') == 'forest')
            and len(w['nodes']) > 3 and w['nodes'][0] == w['nodes'][-1]]
    for _r in osm.R.values():
        if _r.get('tags', {}).get('natural') == 'wood' or _r.get('tags', {}).get('landuse') == 'forest':
            _ou, _in = [], []
            for _m in _r.get('members', []):
                if _m['type'] == 'way' and _m['ref'] in osm.W and len(osm.W[_m['ref']]['nodes']) >= 2:
                    (_in if _m.get('role') == 'inner' else _ou).append(shapely.geometry.LineString(osm.pts(osm.W[_m['ref']])))
            _op = list(_polygonize(unary_union(_ou)))
            if _op:
                _ip = unary_union(list(_polygonize(unary_union(_in)))) if _in else Polygon()
                _wps.append(unary_union(_op).difference(_ip).buffer(0))
    for _wx in TR.get('woods_extra', ()):
        _wps.append(Polygon(_wx).buffer(0))
    if _wps:
        wood_u = unary_union([p for p in _wps if not p.is_empty]).intersection(EXT.buffer(-2.0)).buffer(0)
        shapely.prepare(wood_u)
for p, cr, l, gb in zip(P, D, L, G):
    _, j = T.query(p, 7); q = P[j]-P[j].mean(0); s = np.linalg.svd(q, compute_uv=False); lin = s[1]/max(s[0], 1e-6); pt = Point(p); u = rng.random()
    tl = TALL[np.argmin(np.hypot(*(P-p).T))]; near_big = far(big, pt) < 75
    row = near_big and AREA.contains(pt) and lin < .55        # poplar streets: rows on the inner side of the boundary, small maples on the outer side
    if any(math.hypot(p[0]-x, p[1]-y) < r_ for x, y, r_ in TR.get('low', [])): k = 'thuja' if u < .6 else 'shrub'          # open squares: only low planting
    elif row: k = 'poplar' if u < .85 else 'birch'
    elif tl: k = 'poplar' if u < (.85 if near_big or lin < .45 else .6) else 'birch' if u < .9 else 'linden'
    elif pk_.contains(pt): k = 'spruce' if cr < 1.5 and u < .4 else 'thuja' if cr < 1.6 and u < .75 else 'linden'
    elif far(pob, pt) < 30 or near_big: k = 'maple' if u < .75 else 'linden'
    else: k = 'shrub' if cr < 1.0 and u < .4 else 'birch' if u < .25 else 'spruce' if u < .31 else 'maple' if u < .68 else 'linden'
    if k in ('poplar', 'birch') and not TR.get('yard_poplars', False) and ground.blds.distance(pt) < 34.0:
        k = 'maple' if u < .55 else 'linden'
    R = float(np.clip(cr*1.25+.5, 1.2, 4.2)); H = {'poplar': rng.uniform(17, 25) if near_big else rng.uniform(14, 22), 'birch': rng.uniform(9, 15), 'maple': 4+R*2.1, 'linden': 4.5+R*2.3, 'spruce': 4+R*3.2, 'thuja': rng.uniform(2, 3.6), 'shrub': rng.uniform(1.2, 2.2)}[k]
    if not wood_u.is_empty and wood_u.contains(pt) and k in ('maple', 'linden', 'birch', 'spruce'):
        R = max(R, float(rng.uniform(3.6, 4.35)))
        H = max(H, float(rng.uniform(13.0, 20.5)))
    c = p-LEAN*H*(.35 if k == 'poplar' else .55)
    for step in (0, .8, 1.6, 2.4, 3.2):          # nudge trunks off paths and walls; drop if nothing fits
        a = rng.uniform(0, 6.283, 8 if step else 1); Q = c+step*np.column_stack([np.cos(a), np.sin(a)]); ok = ~shapely.contains_xy(nogo, *Q.T) & shapely.contains_xy(EXT.buffer(-1.5), *Q.T)
        if ok.any(): c = Q[np.argmax(ok)]; out.append([round(float(c[0]), 2), round(float(c[1]), 2), round(R, 2), round(float(H), 1), k]); break
A = np.array([o_[:2] for o_ in out]); t = cKDTree(A); drop = set()
for i, j in sorted(t.query_pairs(1.7)): i in drop or drop.add(j)
out = [o_ for i, o_ in enumerate(out) if i not in drop]
if not wood_u.is_empty:
    # Closed-canopy infill for leaf-off deciduous OSM woods (skips roads, medians, ponds, buildings, clearings & existing trunks)
    wood_nogo = unary_union([
        nogo,
        ground.blds.buffer(4.5),
        ground.main.buffer(5.2),
        ground.yard.buffer(2.8),
        ground.median.buffer(2.0),
        C.get('cmedian', Polygon()).buffer(1.5),
        C['walk'].buffer(1.8),
    ])
    wood_fill = wood_u.difference(wood_nogo).buffer(0)
    wood_core = wood_u.buffer(-7.5)
    shapely.prepare(wood_fill)
    shapely.prepare(wood_core)
    wx0, wy0, wx1, wy1 = wood_fill.bounds
    sp = float(TR.get('wood_spacing', 6.2))
    dy = sp * 0.866
    ys = np.arange(wy0 + 2.0, wy1, dy)
    cand_xy = []
    for ri, yv in enumerate(ys):
        xs = np.arange(wx0 + 2.0 + (ri % 2) * (sp * 0.5), wx1, sp)
        jx = xs + rng.uniform(-1.65, 1.65, len(xs))
        jy_ = np.full_like(xs, yv) + rng.uniform(-1.65, 1.65, len(xs))
        cand_xy.append(np.column_stack([jx, jy_]))
    if cand_xy:
        C_xy = np.vstack(cand_xy)
        C_xy = C_xy[shapely.contains_xy(wood_fill, C_xy[:, 0], C_xy[:, 1])]
        ex_tree = cKDTree(np.array([o_[:2] for o_ in out])) if out else None
        if ex_tree is not None and len(C_xy):
            d_ex, _ = ex_tree.query(C_xy, k=1)
            C_xy = C_xy[d_ex >= sp * 0.74]
        in_core = shapely.contains_xy(wood_core, C_xy[:, 0], C_xy[:, 1]) if len(C_xy) else np.zeros(0, bool)
        for (cx, cy), ic in zip(C_xy, in_core):
            u_ = rng.random()
            if not ic and u_ < 0.28:
                k_ = 'shrub' if u_ < 0.08 else 'maple' if u_ < 0.19 else 'linden'
                R_ = float(rng.uniform(1.4, 2.0) if k_ == 'shrub' else rng.uniform(2.6, 3.5))
                H_ = float(rng.uniform(1.8, 2.8) if k_ == 'shrub' else rng.uniform(6.5, 11.5))
            else:
                k_ = ('linden' if u_ < 0.42 else 'maple' if u_ < 0.78 else 'birch' if u_ < 0.88
                      else 'spruce' if u_ < 0.95 else 'poplar')
                if k_ == 'poplar' and not TR.get('yard_poplars', False) and ground.blds.distance(Point(cx, cy)) < 34.0:
                    k_ = 'linden'
                R_ = float(rng.uniform(2.0, 2.45) if k_ == 'poplar' else rng.uniform(3.15, 3.65) if k_ in ('birch', 'spruce') else rng.uniform(3.85, 4.45))
                H_ = float(rng.uniform(18.5, 24.5) if k_ == 'poplar' else rng.uniform(12.5, 18.0) if k_ in ('birch', 'spruce') else rng.uniform(13.5, 20.5))
            out.append([round(float(cx), 2), round(float(cy), 2), round(R_, 2), round(H_, 1), k_])
json.dump(out, open(f'{DIR}/data/trees.json', 'w'), separators=(',', ':'))
import collections; print(len(out), collections.Counter(o_[4] for o_ in out))
I = Image.open(f'{DIR}/data/sat.jpg'); dr = ImageDraw.Draw(I); COL = dict(poplar='#ffe000', birch='#ffffff', maple='#ff8040', linden='#ff40ff', spruce='#00e0ff', thuja='#40ffb0', shrub='#ff3030')
for x, y, R, H, k in out: x, y = np.array([x, y])+LEAN*H*(.35 if k == 'poplar' else .55); a, b_ = px(x, y); q = R/PX*.8; dr.ellipse((a-q, b_-q, a+q, b_+q), outline=COL[k], width=1)
x0, y0, x1, y1 = EXT.bounds; a, b_ = px(x0, y1); c, d_ = px(x1, y0); I.crop((int(a), int(b_), int(c), int(d_))).save(f'{DIR}/data/trees_check.jpg', quality=90)
