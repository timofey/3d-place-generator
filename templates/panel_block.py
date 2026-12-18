"""Soviet panel housing: 9-storey section blocks (`apartment`) and 12-14 storey point blocks (`tower`).  Looks come from styles.py."""
import math, numpy as np, mapbox_earcut as earcut, shapely
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import unary_union
from geo import ring
import ground
from facade import Face, flat, levels, roof
def free_name(S, n):
    """house numbers repeat between streets: keep one object per building"""
    while n in S.nodes: n += '+'
    return n
FL = 2.8                     # panel-block storey height
# ------------------------------------------------------------------ 9-storey panel blocks
BAL, WALL, STAIR = 13.2, 10.3, 9.0      # street balcony group / street wall zone / courtyard stair bay (m), section = 23.5
def fill_court(a, b, cb):
    """window bays between two stairwells"""
    g = b-a; out = []
    if g < 1.6: return [(a, b, 'blank')] if g > .02 else []
    n = max(1, round(g/3.6)); w = g/n
    for i in range(n): out.append((a+i*w, a+(i+1)*w, ('bal1' if cb and n >= 3 and i == n//2 else 'w3' if i in (0, n-1) and w > 2.9 else 'w2')))
    return out
def fill_street(a, b, zones):
    out = []; cur = a
    for z0, z1 in zones+[(b, b)]:
        g = z0-cur
        if g > .02:
            if g <= BAL+2.5: out.append((cur, z0, 'bal' if g > 2.2 else 'blank'))
            else:                                # corner leftovers: alternate balcony / wall
                first = cur > a+.1; x = cur; k = 0
                while z0-x > .02:
                    w = min([6.6, 7.0][k % 2] if not first else [6.6, 7.0][k % 2], z0-x); w = z0-x if z0-x-w < 3 else w; out.append((x, x+w, ['bal', 'wall'][k % 2])); x += w; k += 1
        if z1 > z0: out.append((z0, z1, 'wall'))
        cur = max(cur, z1)
    return out
def apartment(S, bid, tags, p, ents, others, passages, st):
    rng = np.random.default_rng(bid % 2**32); node = free_name(S, f"house_{st['num']}"); nfl = int(tags.get('building:levels', 9)); c = ring(p, .8); n = len(c); zb, zg = levels(p)
    z0 = zg+.55; ztop = z0+nfl*FL; H = ztop+1.15; E = [(e, np.array([e.x, e.y])) for e, t in ents if p.exterior.distance(e) < .6]
    edges = [(c[i], c[(i+1) % n]) for i in range(n)]; L = [float(np.hypot(*(b-a))) for a, b in edges]; D = [(b-a)/l for (a, b), l in zip(edges, L)]; N = [np.array([d[1], -d[0]]) for d in D]
    own = [[] for _ in edges]; proj = [[] for _ in edges]
    for pt, e in E:                              # each stairwell belongs to its nearest edge and is projected through the block
        i = min(range(n), key=lambda i: LineString(edges[i]).distance(pt)-(0.3 if L[i] > 9 else 0)); s = float((e-edges[i][0])@D[i]); own[i].append(s); ray = LineString([e-N[i]*2, e-N[i]*22])
        hit = [(Point(e).distance(ray.intersection(LineString(edges[k]))), k) for k in range(n) if k != i and ray.intersects(LineString(edges[k]))]
        if hit: k = min(hit)[1]; proj[k].append(float((np.array(ray.intersection(LineString(edges[k])).coords[0])-edges[k][0])@D[k]))
    mw = lambda col, kind=None: (f"panel_{kind or st['wall']}_{st['seam']}", col); relief = ('panel_relief_light', st['stair']); pl = ('plinth', st['plinth']); roofs = []
    for i in range(n):
        f = Face(S, node, *edges[i], rng); l = L[i]; convex = lambda k: (D[k-1][0]*D[k][1]-D[k-1][1]*D[k][0]) > .3
        mid = np.array(f.P(l/2, 0, .7)[:2]); cover = any(o.contains(Point(mid)) and h > 15 for o, h in others)
        pas_g = [(float((np.array(g.intersection(LineString(edges[i])).coords[0])-edges[i][0])@D[i]), g) for g in passages if g.intersects(LineString(edges[i])) and g.intersection(LineString(edges[i])).geom_type == 'Point']; pas = [s for s, g in pas_g]
        if own[i]:
            col = st['court']; bays = []; x = 0
            for s in sorted(own[i]):
                a, b = max(x, s-STAIR/2), min(l, s+STAIR/2)
                if a-x < 1.2: a = x
                if l-b < 1.2: b = l
                if b-a < 4: continue
                bays += fill_court(x, a, st['cbalc'])+[(a, b, 'stair', s)]; x = b
            bays += fill_court(x, l, st['cbalc'])
        elif proj[i] and l > 12:
            col = st['street']; z = []
            for s in sorted(proj[i]):
                a, b = max(0, s-WALL/2), min(l, s+WALL/2)
                if z and a < z[-1][1]+2: continue
                if b-a > 3: z.append((a, b))
            bays = fill_street(0, l, z)
        elif l < 2.6 or cover: col = st['street']; bays = [(0, l, 'blank')]
        elif l < 16 and convex(i) and convex((i+1) % n): col = st['end'] or st['street']; k = max(1, round(l/3.6)); bays = [(j*l/k, (j+1)*l/k, 'blank') for j in range(k)]
        elif l > 24: col = st['street']; bays = fill_street(0, l, [])
        else: col = st['court']; bays = fill_court(0, l, False)
        wall = mw(col); rowtop = [(f_, z0+f_*FL) for f_ in range(nfl)]
        blocked = lambda a, b, fl: fl < 2 and any(a < s+2.4 and b > s-2.4 for s in pas)
        def rest(mat, x0, x1, z, z1, f=f):       # the part of a skipped cell beside the arch frame, otherwise a see-through gap
            iv = [(x0, x1)]
            for s in pas: iv = [q for a_, b_ in iv for q in ((a_, min(b_, s-2.4)), (max(a_, s+2.4), b_)) if q[1]-q[0] > .005]
            for a_, b_ in iv: f.cell(mat, a_, b_, z, z1, atlas=False)
        f.rect(pl, 0, l, zb, z0, 0) if not pas else [f.rect(pl, a, b, zb, z0, 0) for a, b in zip([0]+[s+2.2 for s in sorted(pas)], [s-2.2 for s in sorted(pas)]+[l])]
        for s, g in pas_g:                       # drive-through arch, two storeys high, along the passage so both halves meet in the middle
            zt = z0+2*FL-.5; A = np.array(f.P(s, 0)[:2]); G = np.array(g.coords); j = min(range(len(G)-1), key=lambda j: LineString(G[j:j+2]).distance(Point(A))); t = (G[j+1]-G[j])/np.hypot(*(G[j+1]-G[j]))
            ch = LineString([A-t*40, A+t*40]).intersection(Polygon(c)); seg = min(getattr(ch, 'geoms', [ch]), key=lambda q: q.distance(Point(A)))
            Q = np.array(seg.coords) if seg.geom_type == 'LineString' else A[None]; v = (Q[np.argmax(np.hypot(*(Q-A).T))]-A)/2; vu, vo = float(v@f.d), float(v@f.n)
            if not -9 < vo < -3: vu, vo = 0., -6.3
            for u, sg in ((s-2.2, 0), (s+2.2, 1)):
                q = [(u, zb, 0), (u+vu, zb, vo), (u+vu, zt, vo), (u, zt, 0)]; f.q(('concrete', '#a7a299'), q if not sg else q[::-1], [(0, 0), (3, 0), (3, 2), (0, 2)] if not sg else [(0, 2), (3, 2), (3, 0), (0, 0)])
            f.q(('concrete', '#a7a299'), [(s-2.2+vu, zt, vo), (s+2.2+vu, zt, vo), (s+2.2, zt, 0), (s-2.2, zt, 0)], [(0, 0), (1.5, 0), (1.5, 3), (0, 3)])
            for a, b in ((s-2.4, s-2.2), (s+2.2, s+2.4)): f.rect(('concrete', '#a7a299'), max(0, a), min(l, b), z0, z0+2*FL, .01)
            f.rect(('concrete', '#a7a299'), s-2.4, s+2.4, zt, z0+2*FL, .01)
        for bay in bays:
            a, b, kind = bay[:3]; w = b-a; acol = wall
            if kind == 'stair':
                s = bay[3]; cw = min(3.3, w*.4); m0, m1 = np.clip(s-cw/2, a+.02, b-.02), np.clip(s+cw/2, a+.02, b-.02)
                for fl, z in rowtop:
                    if blocked(a, b, fl): rest(relief, a, b, z, z+FL); continue
                    for x0, x1 in ((a, m0), (m1, b)):
                        if x1-x0 > 1.9: h = ((x0+x1)/2-.65, (x0+x1)/2+.65, z+.88, z+2.33); f.cell(relief, x0, x1, z, z+FL, h); f.window(*h)
                        elif x1-x0 > .05: f.cell(relief, x0, x1, z, z+FL)
                    if fl == 0: f.cell(relief, m0, m1, z, z+FL)
                    else: x = (m0+m1)/2; ww = min(1.3, (m1-m0)/2-.25); h = (x-ww, x+ww, z+.5, z+1.32); f.cell(relief, m0, m1, z, z+FL, h); f.window(*h, 'winstair', (2, 4), ac=0)
                f.cell(relief, a, b, ztop, H)
                # entrance portal
                pc = ('paint', st['portal'], .7); x = (m0+m1)/2; g = float(ground.H(*f.P(x, 0, 1)[:2]))+ground.KERB; h = 2.75; f.box(pc, x-2.5, x+2.5, g+h, g+h+.22, 0, 2.0, bottom=True)
                f.box(pc, x-2.3, x-.55, g-.3, g+h, 0, 1.6); f.box(pc, x+2.1, x+2.3, g-.3, g+h, 0, 1.6); f.rect(pc, x-.55, x+2.1, g, g+h, .03); f.rect(('paint', '#e0794c', .7), x-1.75, x-1.15, g+.25, g+h-.2, 1.61)
                f.q(('door', '#ffffff', .5), [(x+.25, g+.15, .05), (x+1.25, g+.15, .05), (x+1.25, g+2.25, .05), (x+.25, g+2.25, .05)], [(0, 1), (1, 1), (1, 0), (0, 0)]); f.box(('concrete', '#b5b1a8'), x-2.4, x+2.4, g-.3, g+.15, 0, 2.3)
                hb = Face(S, node, f.P(x-2.8, 0, -.5), f.P(x+2.8, 0, -.5), rng); roofs.append(hb)
            elif kind in ('w2', 'w3', 'wall', 'blank'):
                cols = [(a, b)] if kind in ('w2', 'w3') else [(a+k*w/max(1, round(w/3.45)), a+(k+1)*w/max(1, round(w/3.45))) for k in range(max(1, round(w/3.45)))]
                for j, (x0, x1) in enumerate(cols):
                    hw = min(1.0 if kind == 'w3' else .73, (x1-x0)/2-.3); m = (x0+x1)/2; mat = mw(st['sstripe']) if st['sstripe'] and kind == 'wall' and j % 2 == 1 else wall
                    for fl, z in rowtop:
                        if blocked(x0, x1, fl): rest(mat, x0, x1, z, z+FL); continue
                        if kind == 'blank' or hw < .4: f.cell(mat, x0, x1, z, z+FL); continue
                        h = (m-hw, m+hw, z+.88, z+2.33); f.cell(mat, x0, x1, z, z+FL, h, patch=mw(st['patch']) if st['patch'] else None); f.window(*h, *(('win3', (4, 4)) if hw > .9 else ('win2', (4, 4))))
                    f.cell(mat, x0, x1, ztop, H)
            else: balconies(f, a, b, z0, nfl, st, wall, rng, blocked, rest=rest); [f.cell(wall, a+k*w/max(1, round(w/3.5)), a+(k+1)*w/max(1, round(w/3.5)), ztop, H) for k in range(max(1, round(w/3.5)))]
    roof(S, node, p, c, H, st['trim'])
    for hb in roofs:                             # lift machine rooms above every stairwell
        m = mw(st['court'], 'plain'); z = H-.35; o = -5.2; hh = H+2.1
        for a, b in ((hb.P(0, 0), hb.P(hb.L, 0)), (hb.P(hb.L, 0), hb.P(hb.L, 0, o)), (hb.P(hb.L, 0, o), hb.P(0, 0, o)), (hb.P(0, 0, o), hb.P(0, 0))): g = Face(S, node, a, b, rng); g.rect(('concrete', '#c2beb5'), 0, g.L, z, hh); g.rect(('paint', st['trim'], .7), -.1, g.L+.1, hh-.05, hh+.15, .1)
        flat(S, node, Polygon([hb.P(-.1, 0, .1)[:2], hb.P(hb.L+.1, 0, .1)[:2], hb.P(hb.L+.1, 0, o-.1)[:2], hb.P(-.1, 0, o-.1)[:2]]).buffer(0), hh+.15, ('bitumen', '#b5b3af'))
        for u in (-4.5, hb.L+4.5):               # ventilation shafts
            if p.buffer(-1).contains(Point(hb.P(u, 0, -5)[:2])):
                for a, b in (((u, -4.5), (u+1.6, -4.5)), ((u+1.6, -4.5), (u+1.6, -5.4)), ((u+1.6, -5.4), (u, -5.4)), ((u, -5.4), (u, -4.5))): Face(S, node, hb.P(a[0], 0, a[1]), hb.P(b[0], 0, b[1]), rng).rect(('concrete', '#b5b1a9'), 0, math.dist(a, b), z, z+1.5)
                flat(S, node, Polygon([hb.P(u+x, 0, y)[:2] for x, y in ((0, -4.5), (1.6, -4.5), (1.6, -5.4), (0, -5.4))]), z+1.5, ('concrete', '#8f8b83'))
    S.extras[node] = dict(osm_id=bid, number=st['num'], storeys=nfl, stairwells=len(E), verified_views=st['seen'])
def balconies(f, a, b, z0, nfl, st, wall, rng, blocked, dep=1.15, fh=FL, rest=None):
    w = b-a; k = max(1, round(w/3.3)); uw = w/k; par = (st.get('btex', 'pebble'), st['balc']); e = .06; a0, b0 = a+e, b-e
    for fl in range(nfl):
        z = z0+fl*fh; zp, zt, zn = z-.28, z+1.0, z+fh-.28
        if blocked(a, b, fl):
            [f.cell(wall, a+j*uw, a+(j+1)*uw, z, z+fh) for j in range(k) if not blocked(a+j*uw, a+(j+1)*uw, fl)]
            rest and [rest(wall, a+j*uw, a+(j+1)*uw, z, z+fh) for j in range(k) if blocked(a+j*uw, a+(j+1)*uw, fl)]; continue
        f.box(par, a0, b0, zp, zt, 0, dep, bottom=True, top=False, sc=2.2); f.rect(('concrete', '#8e8a82'), a0, b0, zp, zp+.16, dep+.015)
        styles = []
        for j in range(k):
            x0, x1 = max(a0, a+j*uw), min(b0, a+(j+1)*uw); op = rng.random() < (.17 if fl < nfl-1 else .3); styles.append(op)
            if not op:
                f.glaze('loggia', (4, 4), x0, x1, zt, zn, dep-.03)
                for x, s_, first in ((x0, 0, j == 0), (x1, 1, j == k-1)):
                    if first or (j and s_ == 0 and styles[j-1]) or s_ == 1: 
                        q = [(x, zt, 0), (x, zt, dep-.03), (x, zn, dep-.03), (x, zn, 0)]; q = q if s_ == 0 else [q[1], q[0], q[3], q[2]]; t = rng.integers(4)/4; f.q(('loggia', '#ffffff'), q, [(0, t+.25), (.12, t+.25), (.12, t), (0, t)])
            else:                                # open loggia: real recess with window + balcony door behind
                f.cell(wall, x0, x1, z, zn); m = (x0+x1)/2; f.glaze('win2', (4, 4), m-.9, m+.35, z+.88, z+2.3, .02); f.glaze('win2', (4, 4), m+.38, m+1.1, z+.1, z+2.3, .02, k=9)
                f.q(('concrete', '#8a867e', None, 'ds'), [(x0, zt, dep-.1), (x1, zt, dep-.1), (x1, zt, dep), (x0, zt, dep)], [(0, 0), (1, 0), (1, .1), (0, .1)]); f.q(('concrete', '#8a867e', None, 'ds'), [(x0, z, 0), (x1, z, 0), (x1, z, dep), (x0, z, dep)], [(0, 0), (1, 0), (1, .4), (0, .4)])
                for x in (x0, x1): f.q(('concrete', '#a5a199', None, 'ds'), [(x, zt, 0), (x, zt, dep-.12), (x, zn, dep-.12), (x, zn, 0)], [(0, 0), (.4, 0), (.4, .5), (0, .5)])
        if st.get('arc') and w > 5:              # house 35: white quarter-circle fillers, side alternates by floor
            j = rng.integers(k); right = fl % 2; r = 1.35; x = a0+(j+1)*uw if right else a0+j*uw; x = np.clip(x, a0, b0); sg = -1 if right else 1
            pts = [(x, zt)]+[(x+sg*r*(1-math.sin(t)), zt+r*(1-math.cos(t))) for t in np.linspace(0, math.pi/2, 9)]; P = [f.P(u, zz, dep) for u, zz in pts]; tri = [(0, i, i+1) if sg > 0 else (0, i+1, i) for i in range(1, 9)]; f.S.add(f.node, par, P, [(u/2, zz/2) for u, zz in pts], np.array(tri))
    z = z0+nfl*fh-.28; f.box(('concrete', '#97938a'), a0-.05, b0+.05, z, z+.14, 0, dep+.12, bottom=True)
    f.cell(wall, a, b, z+.14, z0+nfl*fh, atlas=False)      # wall between the top cap and the attic band above
    for fl in range(nfl):                                  # thin wall strips at both ends, otherwise a see-through slit
        zz = z0+fl*fh
        if not blocked(a, b, fl): [f.cell(wall, x0, x1, zz, zz+fh, atlas=False) for x0, x1 in ((a, a0), (b0, b))]
# ------------------------------------------------------------------ everything else
def tower(S, bid, tags, p, st, others):
    rng = np.random.default_rng(bid % 2**32); node = free_name(S, f"house_{st['num']}"); nfl = int(tags.get('building:levels', 12)); c = ring(p, .3); n = len(c); zb, zg = levels(p); z0 = zg+st.get('base', 1.3); top = z0+nfl*FL; H = top+st.get('attic', 1.6)
    br = st['wall'] == 'brick'; mat = lambda col: ('brick', col) if br else ('panel_plain_dark', col); kw = dict(atlas=not br, sc=2.0)
    for i in range(n):
        f = Face(S, node, c[i], c[(i+1) % n], rng); l = f.L; a, b = c[i]-c[i-1], c[(i+2) % n]-c[(i+1) % n]; cx0 = a[0]*f.d[1]-a[1]*f.d[0] > 0; cx1 = f.d[0]*b[1]-f.d[1]*b[0] > 0; f.rect(('plinth', st['plinth']), 0, l, zb, z0)
        bal = 4.8 < l < 9.5 and not (cx0 and cx1) or (3.2 < l and not cx0 and not cx1); k = max(1, round(l/3.5)); col = st['accent'] if not cx0 and not cx1 else st['col']; k = max(1, round(l/st.get('sp', 3.5)))
        az = math.degrees(math.atan2(f.n[0], f.n[1])) % 360; pick = lambda d: next((v for q, v in d.items() if abs((q-az+180) % 360-180) < 12), None)
        if l > 6 and pick(st.get('win', {})) is not None:      # explicit window columns (fractions of the face); [] = blank wall
            fr = pick(st['win']); ed = [0]+[(a+b)/2*l for a, b in zip(fr, fr[1:])]+[l]
            for u0, u1, m in zip(ed, ed[1:], [q*l for q in fr] or [None]):
                for fl in range(nfl):
                    z = z0+fl*FL; h = (m-.8, m+.8, z+.85, z+2.3) if m else None; f.cell(mat(st['col']), u0, u1, z, z+FL, h, 0, **kw); h and f.window(*h)
            f.cell(mat(st['col']), 0, l, top, H, None, 0, False, 2.0); continue
        if 'bal' in st:
            az = math.degrees(math.atan2(f.n[0], f.n[1])) % 360; seg = sorted((l*a, l*b) for nn, ll, a, b in st['bal'] if abs((nn-az+180) % 360-180) < 12 and abs(ll-l) < .35); u = 0; wins = []
            for a, b in seg:
                if a-u > .05: wins.append((u, a))
                balconies(f, a, b, z0, nfl, {**st, 'btex': 'paint'}, ('panel_plain_light', st['accent']), rng, lambda *_: False, .95); u = b
            if l-u > .05: wins.append((u, l))
            for a, b in wins:
                k = max(1, round((b-a)/3.5)); w = (b-a)/k
                for j in range(k):
                    m = a+(j+.5)*w
                    for fl in range(nfl):
                        z = z0+fl*FL; h = (m-.72, m+.72, z+.85, z+2.3) if w > 2.3 else None; f.cell(mat(st['col']), a+j*w, a+(j+1)*w, z, z+FL, h, 0, **kw)
                        if h: f.window(*h)
            f.cell(mat(st['col']), 0, l, top, H, None, 0, False, 2.0); continue
        if bal and l > 3.2:
            balconies(f, .3, l-.3, z0, nfl, {**st, 'btex': 'pebble' if br else 'paint'}, mat(col) if not br else ('panel_plain_light', col), rng, lambda *_: False, .95)
            for u0, u1 in ((0, .3), (l-.3, l)): f.cell(mat(col), u0, u1, z0, top, None, 0, False, 2.0)
            f.cell(mat(col), 0, l, top, H, None, 0, False, 2.0); continue
        for j in range(k):
            u0, u1 = j*l/k, (j+1)*l/k; m = (u0+u1)/2
            for fl in range(nfl):
                z = z0+fl*FL; h = (m-.75, m+.75, z+.85, z+2.3) if l > 2.4 and (k > 1 or l > 2.8) else None; f.cell(mat(col), u0, u1, z, z+FL, h, 0, **kw)
                if h: f.window(*h)
            f.cell(mat(col), u0, u1, top, H, None, 0, **kw)
    roof(S, node, p, c, H, '#8f887c'); q = p.centroid.buffer(4, cap_style=3); qc = ring(q, .1)
    for a, b in zip(qc, np.roll(qc, -1, 0)): g = Face(S, node, a, b, rng); g.rect((('brick', st['col']) if br else ('concrete', st['col'])), 0, g.L, H-.4, H+3)
    flat(S, node, q, H+3, ('bitumen', '#b5b3af')); S.extras[node] = dict(osm_id=bid, number=st['num'], storeys=nfl)
