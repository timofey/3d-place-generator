"""Trees from data/trees.json (scripts/detect_trees.py). A few mesh variants per kind, GPU-instanced.
Foliage = alpha cards on the crown surface, facing outwards with crown-centre normals for soft shading."""
import json, math, numpy as np
from ground import H; from geo import ROOT, DIR
K = .13
#        crown profile: (height fraction -> radius fraction), crown base, card size, cards, leaf texture, tint, bark, unit height / radius of the model
def prof(kind, t):
    if kind == 'poplar': return np.interp(t, [0, .12, .4, .8, 1], [.35, .85, 1, .62, .10])
    if kind == 'spruce': return np.interp(t, [0, .06, 1], [.6, 1, .04])
    if kind == 'thuja': return np.interp(t, [0, .25, .7, 1], [.75, 1, .7, .1])
    if kind == 'birch': return np.interp(t, [0, .3, .65, 1], [.45, 1, .75, .15])
    return np.sin(np.clip(t*.86+.12, 0, 1)*math.pi)**.6
KIND = {'poplar': (18, 1.75, .10, 1.25, 300, 'leaf_poplar', ('#ffffff', '#e6efd8', '#f4f0cf'), 'bark'), 'birch': (12, 2.4, .22, 1.3, 210, 'leaf_birch', ('#ffffff', '#f3f3d2'), 'bark_birch'),
        'maple': (9, 2.9, .24, 1.5, 230, 'leaf_broad', ('#ffffff', '#f2f5d6', '#dfe8cf'), 'bark'), 'linden': (10, 3.0, .20, 1.5, 250, 'leaf_broad', ('#e2ecc9', '#f5f1d0'), 'bark'),
        'spruce': (11, 2.5, .04, 1.35, 240, 'leaf_conifer', ('#ffffff', '#dfeaf2'), 'bark'), 'thuja': (3, .75, .02, .55, 80, 'leaf_conifer', ('#e9f0c8',), 'bark'), 'shrub': (1.7, 1.0, .02, .75, 60, 'leaf_broad', ('#e8efd0', '#f3ecc0'), 'bark')}
def tube(S, node, m, p0, p1, r0, r1, k=6):
    d = p1-p0; L = np.linalg.norm(d); d = d/L; a = np.cross(d, [1., 0, 0] if abs(d[0]) < .9 else [0, 1., 0]); a /= np.linalg.norm(a); b = np.cross(d, a); t = np.linspace(0, 2*math.pi, k+1); c = np.cos(t)[:, None]*a+np.sin(t)[:, None]*b
    i = np.arange(k); n = k+1; S.add(node, m, np.vstack([p0+c*r0, p1+c*r1]), np.vstack([np.column_stack([t/6.28, 0*t]), np.column_stack([t/6.28, 0*t+L/2])]), np.vstack([np.column_stack([i, i+1, i+n]), np.column_stack([i+1, i+n+1, i+n])]), nrm=np.vstack([c, c]))
def model(S, node, kind, tint, seed, whitewash=True):
    Hh, R, base, cs, n, leaf, _, bark = KIND[kind]; g = np.random.default_rng(seed); z0 = Hh*base; b = (bark, '#ffffff'); tr = {'poplar': .20, 'birch': .11, 'maple': .13, 'linden': .14, 'spruce': .14}.get(kind, 0)
    if tr:
        wash = whitewash and kind in ('poplar', 'maple', 'linden'); zw = 1.25 if wash else 0; P = lambda *v: np.array(v, float)
        if wash: tube(S, node, ('paint', '#e4e2da', .9), P(0, 0, -.3), P(0, 0, zw), tr*1.12, tr, 8)
        tube(S, node, b, P(0, 0, zw if wash else -.3), P(0, 0, Hh*.55), tr, tr*.55, 7); tube(S, node, b, P(0, 0, Hh*.55), P(0, 0, Hh*.93), tr*.55, .03, 5)
        for i in range(0 if kind == 'spruce' else 9): t = g.uniform(.05, .6); a = g.uniform(0, 6.283); z = z0+(Hh-z0)*t; r = R*prof(kind, min(1, t+.2))*.75; up = 3.2 if kind == 'poplar' else 1.5; tube(S, node, b, P(0, 0, z), P(r*math.cos(a), r*math.sin(a), min(Hh*.95, z+up)), tr*.35, .02, 4)
    f = np.arange(n)+.5; t = 1-(1-f/n)**(.9 if kind != 'spruce' else .62) if kind != 'spruce' else 1-np.sqrt(1-f/n); a = f*2.39996+g.normal(0, .25, n); rr = R*np.array([prof(kind, q) for q in t])*np.sqrt(g.uniform(.18, 1.0, n)); z = z0+(Hh-z0)*np.clip(t+g.normal(0, .02, n), 0, 1)
    c = np.column_stack([rr*np.cos(a), rr*np.sin(a), z]); ctr = np.column_stack([0*z, 0*z, z0+(Hh-z0)*.45+(z-z0-(Hh-z0)*.45)*(.75 if kind == 'poplar' else .25)]); out = c-ctr; out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-6)
    nn = out+g.normal(0, .6, (n, 3)); nn /= np.linalg.norm(nn, axis=1, keepdims=True); x = np.cross(nn, [0, 0, 1.]); x /= np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-6); y = np.cross(nn, x); w = g.uniform(0, 6.283, n)[:, None]; u = x*np.cos(w)+y*np.sin(w); v = np.cross(nn, u); s = (cs*g.uniform(.7, 1.15, n)*(1-.35*t if kind in ('poplar', 'spruce') else 1))[:, None]*.62
    V = np.stack([c-u*s-v*s, c+u*s-v*s, c+u*s+v*s, c-u*s+v*s], 1); N = np.repeat(out*.8+[0, 0, .35], 4, 0)+.35*np.stack([-u-v, u-v, u+v, -u+v], 1).reshape(-1, 3); N /= np.linalg.norm(N, axis=1, keepdims=True)
    S.add(node, (leaf, tint, .85, 'mask'), V.reshape(-1, 3), np.tile([(0, 0), (1, 0), (1, 1), (0, 1)], (n, 1)), nrm=N)
def build(S):
    import district
    T = json.load(open(f'{DIR}/data/trees.json')); rng = np.random.default_rng(5); by = {}
    for x, y, R, Hh, k in T: v = int(rng.integers(len(KIND[k][6])*2)); by.setdefault((k, v), []).append((x, y, R, Hh))
    order = [(s.split('_')[1], int(s.split('_')[2])) for s in district.opt('TREE_ORDER', ()) if s.startswith('trees_')]
    keys = [q for q in order if q in by] + [q for q in sorted(by) if q not in set(order)]
    ww = district.opt('TREES', {}).get('whitewash', False)
    for k, v in keys:
        L = by[(k, v)]; node = f'trees_{k}_{v}'; tint = KIND[k][6][v % len(KIND[k][6])]; model(S, node, k, tint, 100+v, ww); A = np.array(L); H0, R0 = KIND[k][:2]; sz = A[:, 3]/H0; sr = np.clip(A[:, 2]/R0, .7, 1.45)*(1 if k != 'poplar' else .9)
        if k == 'poplar': sr = np.clip(sr, .75, 1.15)
        S.inst[node] = (np.column_stack([A[:, :2], H(A[:, 0], A[:, 1])+K]), rng.uniform(0, 6.283, len(A)), np.column_stack([sr, sr, sz]))
    print(f'trees {len(T)} in {len(by)} instanced models')
