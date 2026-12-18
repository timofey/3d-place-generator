"""Reusable pitched-roof suburban residential templates: single-family detached homes (`house`),
attached Colonial/Federal townhome rows (`terrace`), and stepped garden apartment blocks (`garden_apartment`).
All geometry is strictly closed and outward-oriented (0 back-face holes in game engines)."""
import math
import numpy as np
import shapely
from shapely.geometry import Polygon, Point, LineString
from shapely.ops import unary_union
import district
import ground
from geo import ring
from facade import Face, flat, levels

# Authentic Mid-Atlantic Colonial palettes
HOUSE_PALETTES = [
    (('brick', '#a45642'), '#2b3036', '#484b4f', '#382c28'),   # Colonial red-terracotta brick, charcoal shutters, charcoal shingles
    (('siding', '#eae5d9'), '#293730', '#4f5357', '#2f4538'),  # Cream/off-white lap siding, forest-green shutters & door
    (('siding', '#a3b1bf'), '#283240', '#464a4e', '#2d3948'),  # Slate-blue lap siding, navy-charcoal shutters
    (('siding', '#cfc8bb'), '#4b2f2d', '#5c554c', '#5c2c2c'),  # Warm greige lap siding, burgundy shutters, weathered-wood roof
    (('siding', '#e2dac8'), '#2e3134', '#585148', '#3c454e'),  # Colonial sand/ivory siding, black shutters
    (('brick', '#8f4b3c'), '#364859', '#494e4b', '#4d2727'),   # Federal red-brown brick, slate-blue shutters
    (('siding', '#bfc7bd'), '#2f3437', '#4e5352', '#353b3e'),  # Soft sage-gray lap siding, charcoal shutters
    (('brick', '#6e6865'), '#25282b', '#434649', '#382a27'),   # Charcoal-taupe brick, black shutters
]

TRIM = ('paint', '#f0eee8', 0.6)
SOFFIT = ('paint', '#dedbd2', 0.7)
FOUNDATION = ('stone', '#9d9589')


def _road_union():
    gs = [g for _, _, g in ground.MAINL] + [g for _, _, g in ground.lines(('service', 'unclassified'))]
    return unary_union(gs) if gs else LineString()


_ROADS = None
_ROAD_ITEMS = None

# streets whose townhomes have no garages (kerb parking): parts of the OSM street name, from config.CURB_PARKING_COURTS
CURB_PARKING_COURTS = district.opt('CURB_PARKING_COURTS', ())


def roads_u():
    global _ROADS
    if _ROADS is None:
        _ROADS = _road_union()
    return _ROADS


def road_items():
    global _ROAD_ITEMS
    if _ROAD_ITEMS is None:
        _ROAD_ITEMS = [(t.get('name', ''), g) for _, t, g in ground.MAINL + ground.lines(('service', 'unclassified'))]
    return _ROAD_ITEMS


def _rect_axes(poly):
    """Return CCW rectangle corners c[0..3] ordered so c[0]->c[1] and c[2]->c[3] are the two long edges."""
    r = poly.minimum_rotated_rectangle
    c = np.array(shapely.orient_polygons(r).exterior.coords)[:-1]
    L0 = float(np.hypot(*(c[1] - c[0])))
    L1 = float(np.hypot(*(c[2] - c[1])))
    if L1 > L0:
        c = np.roll(c, -1, axis=0)
        L0, L1 = L1, L0
    u = (c[1] - c[0]) / max(L0, 1e-6)
    v = (c[3] - c[0]) / max(L1, 1e-6)
    return c, u, v, L0, L1


def gable_box(S, node, c_base, z0, z_ridge, roof_mat, ov_eave=0.36, ov_gable=0.28, gable_mat=None, vent=True):
    """Closed 5-face convex gabled roof prism over CCW rectangle c_base[0..3] (c[0]->c[1] = eave 1, c[2]->c[3] = eave 2)."""
    L = float(np.hypot(*(c_base[1] - c_base[0])))
    W = float(np.hypot(*(c_base[3] - c_base[0])))
    if L < 0.4 or W < 0.4:
        return
    u = (c_base[1] - c_base[0]) / L
    v = (c_base[3] - c_base[0]) / W  # points from eave 0->1 across to eave 3->2 (CCW interior direction)
    p0 = c_base[0] - u * ov_gable - v * ov_eave
    p1 = c_base[1] + u * ov_gable - v * ov_eave
    p2 = c_base[2] + u * ov_gable + v * ov_eave
    p3 = c_base[3] - u * ov_gable + v * ov_eave
    r0 = (p0 + p3) * 0.5
    r1 = (p1 + p2) * 0.5
    A0, A1, A2, A3 = (*p0, z0), (*p1, z0), (*p2, z0), (*p3, z0)
    R0, R1 = (*r0, z_ridge), (*r1, z_ridge)
    Lp = L + 2 * ov_gable
    Wp = W + 2 * ov_eave
    slope = math.hypot(Wp * 0.5, z_ridge - z0)
    sc = 2.6
    # Two shingle slopes (normals point outward + upward)
    S.add(node, roof_mat, [A0, A1, R1, R0], [(0, 0), (Lp / sc, 0), (Lp / sc, slope / sc), (0, slope / sc)])
    S.add(node, roof_mat, [A2, A3, R0, R1], [(0, 0), (Lp / sc, 0), (Lp / sc, slope / sc), (0, slope / sc)])
    # Two gable triangles (normals point outward along +u and -u)
    gm = gable_mat or TRIM
    S.add(node, gm, [A1, A2, R1, A3, A0, R0],
          [(0, 0), (Wp / 3.0, 0), (Wp / 6.0, (z_ridge - z0) / 3.0)] * 2,
          [[0, 1, 2], [3, 4, 5]])
    # Closed soffit underside facing downward (0, 0, -1)
    S.add(node, SOFFIT, [A0, A3, A2, A1], [(0, 0), (Wp / 3.0, 0), (Wp / 3.0, Lp / 3.0), (0, Lp / 3.0)])
    # Crisp white fascia strip along the two eaves (closed 6-face thin beam) and small gable vents
    for e_a, e_b in ((p0, p1), (p2, p3)):
        f = Face(S, node, e_a, e_b, None)
        f.box(TRIM, 0, f.L, z0 - 0.14, z0 + 0.03, -0.14, 0.02, bottom=True, back=True)
    if vent and (z_ridge - z0) > 1.3 and Wp > 4.5:
        for ga, gb in ((p1, p2), (p3, p0)):
            fg = Face(S, node, ga, gb, None)
            m = fg.L * 0.5
            zv = z0 + (z_ridge - z0) * 0.52
            fg.box(TRIM, m - 0.28, m + 0.28, zv - 0.32, zv + 0.32, -0.05, 0.03, bottom=True, back=True)


def hip_box(S, node, c_base, z0, z_ridge, roof_mat, ov=0.38):
    """Closed 6-face convex hipped roof prism over CCW rectangle c_base[0..3] (c[0]->c[1] = long edge)."""
    L = float(np.hypot(*(c_base[1] - c_base[0])))
    W = float(np.hypot(*(c_base[3] - c_base[0])))
    if L < 0.4 or W < 0.4:
        return
    u = (c_base[1] - c_base[0]) / L
    v = (c_base[3] - c_base[0]) / W
    p0 = c_base[0] - u * ov - v * ov
    p1 = c_base[1] + u * ov - v * ov
    p2 = c_base[2] + u * ov + v * ov
    p3 = c_base[3] - u * ov + v * ov
    Lp, Wp = L + 2 * ov, W + 2 * ov
    inset = min(Wp * 0.48, Lp * 0.45)
    r0 = (p0 + p3) * 0.5 + u * inset
    r1 = (p1 + p2) * 0.5 - u * inset
    A0, A1, A2, A3 = (*p0, z0), (*p1, z0), (*p2, z0), (*p3, z0)
    R0, R1 = (*r0, z_ridge), (*r1, z_ridge)
    slope = math.hypot(Wp * 0.5, z_ridge - z0)
    sc = 2.6
    S.add(node, roof_mat, [A0, A1, R1, R0, A2, A3, R0, R1],
          [(0, 0), (Lp / sc, 0), ((Lp - inset) / sc, slope / sc), (inset / sc, slope / sc)] * 2)
    S.add(node, roof_mat, [A1, A2, R1, A3, A0, R0],
          [(0, 0), (Wp / sc, 0), (Wp * 0.5 / sc, slope / sc)] * 2,
          [[0, 1, 2], [3, 4, 5]])
    S.add(node, SOFFIT, [A0, A3, A2, A1], [(0, 0), (Wp / 3.0, 0), (Wp / 3.0, Lp / 3.0), (0, Lp / 3.0)])
    for e_a, e_b in ((p0, p1), (p1, p2), (p2, p3), (p3, p0)):
        f = Face(S, node, e_a, e_b, None)
        f.box(TRIM, 0, f.L, z0 - 0.14, z0 + 0.03, -0.14, 0.02, bottom=True, back=True)


def add_dormers(S, node, e_a, e_b, z_eave, z_ridge, depth_half, roof_mat, rng, count=2):
    """Closed Colonial gabled dormers projecting toward the street slope from eave e_a->e_b."""
    L = float(np.hypot(*(e_b - e_a)))
    if L < 7.0 or (z_ridge - z_eave) < 1.6:
        return
    u = (e_b - e_a) / L
    out_n = np.array([u[1], -u[0]])  # outward normal of e_a -> e_b
    in_n = -out_n
    dw, dd = 1.55, min(2.3, depth_half * 0.55)
    z_base = z_eave + 0.25
    z_top = z_base + 1.35
    if z_top + 0.55 > z_ridge + 0.15:
        return
    positions = np.linspace(L * 0.27, L * 0.73, count) if count > 1 else [L * 0.5]
    for uc in positions:
        fc = e_a + u * uc - out_n * 0.55  # recessed 0.55 m upslope from the eave
        # CCW base rectangle of dormer: front edge faces out_n (left->right along u), side edges run along in_n!
        # Check orientation: from d0 to d1 is +u; d3 is d0 + in_n*dd; cross2(+u, in_n) = u_x*(-u_x) ... wait:
        # u = (ux, uy), out_n = (uy, -ux), in_n = (-uy, ux). cross2(u, in_n) = ux*ux - uy*(-uy) = +1 > 0 (CCW!).
        d0 = fc - u * (dw * 0.5)
        d1 = fc + u * (dw * 0.5)
        d2 = d1 + in_n * dd
        d3 = d0 + in_n * dd
        # Closed 4 walls of dormer (sunk down to z_eave - 0.15 so completely sealed inside roof)
        corners = [d0, d1, d2, d3]
        for wi in range(4):
            fa = Face(S, node, corners[wi], corners[(wi + 1) % 4], rng)
            if wi == 0:
                hole = (0.35, fa.L - 0.35, z_base + 0.22, z_top - 0.14)
                fa.cell(('siding', '#eeebe2'), 0, fa.L, z_eave - 0.1, z_top, hole, atlas=False)
                fa.window(*hole, 'win_us', (4, 2), dep=0.09, rev='#f2f0ea', sill=True, ac=0)
            else:
                fa.rect(('siding', '#e8e4da'), 0, fa.L, z_eave - 0.1, z_top)
        # Gable runs perpendicular to eave: ridge runs along in_n, so long edges are d1->d2 and d3->d0!
        gable_box(S, node, np.array([d1, d2, d3, d0]), z_top, z_top + 0.62, roof_mat,
                  ov_eave=0.14, ov_gable=0.14, gable_mat=('siding', '#eeebe2'), vent=False)


def _colonial_window(f, u0, u1, z0, z1, shut_col, shutters=True):
    # Perimeter white casing (top header + left/right stiles) leaving the recessed 6-over-6 glass unobstructed
    f.box(TRIM, u0 - 0.07, u1 + 0.07, z1, z1 + 0.09, 0.0, 0.028, bottom=True)
    f.box(TRIM, u0 - 0.07, u0, z0, z1, 0.0, 0.025, bottom=True)
    f.box(TRIM, u1, u1 + 0.07, z0, z1, 0.0, 0.025, bottom=True)
    f.window(u0, u1, z0, z1, 'win_us', (4, 2), dep=0.11, rev='#f2f0ea', sill=True, ac=0)
    if shutters and u0 > 0.42 and u1 < f.L - 0.42:
        sw = min(0.32, (u1 - u0) * 0.33)
        sm = ('paint', shut_col, 0.55)
        f.box(sm, u0 - 0.09 - sw, u0 - 0.09, z0, z1, 0.0, 0.035, bottom=True)
        f.box(sm, u1 + 0.09, u1 + 0.09 + sw, z0, z1, 0.0, 0.035, bottom=True)


def _entry_door_stoop(f, uc, z0, zb, door_col, porch=False, roof_mat=None):
    """Colonial entry door with white pilaster/transom surround, raised concrete stoop, and optional portico/porch."""
    dw = 1.05
    # Raised concrete stoop down to ground zb
    pw = min(f.L - 0.4, 4.6 if porch else 1.9)
    pd = 1.65 if porch else 1.15
    u_a, u_b = max(0.2, uc - pw * 0.5), min(f.L - 0.2, uc + pw * 0.5)
    f.box(('concrete', '#b9b4aa'), u_a, u_b, zb, z0 + 0.02, 0.0, pd, bottom=True)
    # 2 front steps
    f.box(('concrete', '#aba69c'), max(u_a, uc - 0.85), min(u_b, uc + 0.85), zb, z0 - 0.16, pd, pd + 0.34, bottom=True)
    # White pilaster & entablature surround + colored 6-panel door + transom glass
    f.box(TRIM, uc - dw * 0.5 - 0.18, uc + dw * 0.5 + 0.18, z0, z0 + 2.48, 0.0, 0.04, bottom=True)
    f.rect(('paint', door_col, 0.45), uc - dw * 0.5 + 0.04, uc + dw * 0.5 - 0.04, z0 + 0.02, z0 + 2.10, 0.045)
    f.glaze('win_us', (4, 2), uc - dw * 0.5 + 0.04, uc + dw * 0.5 - 0.04, z0 + 2.15, z0 + 2.40, 0.045, k=0)
    # Covered portico / porch supported by crisp square white columns
    z_can = z0 + 2.68
    cols = np.linspace(u_a + 0.18, u_b - 0.18, max(2, int(round((u_b - u_a) / 2.2)) + 1))
    for cu in cols:
        f.box(TRIM, cu - 0.11, cu + 0.11, z0 + 0.02, z_can, pd - 0.26, pd - 0.04, bottom=True, back=True)
    f.box(TRIM, u_a - 0.08, u_b + 0.08, z_can, z_can + 0.18, 0.0, pd + 0.08, bottom=True, back=True)
    # Low shed overhang top in roof material
    f.box(roof_mat or ('shingle', '#4a4e52', 0.8), u_a - 0.10, u_b + 0.10, z_can + 0.18, z_can + 0.34, 0.0, pd + 0.12, bottom=True, back=True)


def house(S, bid, tags, p, others=()):
    """2-storey American Colonial / suburban detached single-family house."""
    rng = np.random.default_rng(bid % 2**32)
    node = f'house_{bid}'
    c = ring(p, 0.25)
    if len(c) < 3:
        return
    zb, zg = levels(p)
    z0 = zg + 0.42
    nfl = int(float(tags.get('building:levels', 0) or 0)) or (1 if p.area < 95 else 2)
    fh = 2.85
    H = z0 + nfl * fh + 0.15
    wall_mat, shut_col, roof_hex, door_col = HOUSE_PALETTES[int(rng.integers(len(HOUSE_PALETTES)))]
    roof_mat = ('shingle', roof_hex, 0.82)
    # ~30% of siding homes have a brick or stone water-table / front accent elevation
    front_brick = wall_mat[0] == 'siding' and rng.random() < 0.28
    front_mat = ('brick', '#9c523f') if front_brick else wall_mat

    # Identify street-facing edge (closest outward normal toward road network)
    ru = roads_u()
    edges = [(c[i], c[(i + 1) % len(c)]) for i in range(len(c))]
    scores = []
    for i, (a, b) in enumerate(edges):
        d = b - a
        L = float(np.hypot(*d))
        if L < 4.2:
            scores.append(-1e9)
            continue
        n = np.array([d[1], -d[0]]) / L
        mid = (a + b) * 0.5
        probe = Point(*(mid + n * 7.0))
        dist = ru.distance(probe) if not ru.is_empty else 20.0
        scores.append(min(L, 14.0) - dist * 1.4)
    front_idx = int(np.argmax(scores))
    front_n = None
    if scores[front_idx] > -1e8:
        fa, fb = edges[front_idx]
        fd = fb - fa
        front_n = np.array([fd[1], -fd[0]]) / max(float(np.hypot(*fd)), 1e-6)

    # Choose which front-facing edge gets the 2-car garage vs front entry door
    front_edges = [i for i, (a, b) in enumerate(edges)
                   if float(np.hypot(*(b - a))) >= 5.2 and front_n is not None
                   and np.dot(np.array([(b - a)[1], -(b - a)[0]]) / float(np.hypot(*(b - a))), front_n) > 0.72]
    gar_edge, door_edge = front_idx, front_idx
    if len(front_edges) >= 2:
        front_edges.sort(key=lambda i: -float(np.hypot(*(edges[i][1] - edges[i][0]))))
        gar_edge, door_edge = front_edges[0], front_edges[1]

    for i, (a, b) in enumerate(edges):
        if np.hypot(*(b - a)) < 0.08:
            continue
        f = Face(S, node, a, b, rng)
        L = f.L
        is_front_dir = front_n is not None and np.dot(f.n, front_n) > 0.72
        wmat = front_mat if is_front_dir else wall_mat
        f.rect(FOUNDATION, 0, L, zb, z0, 0, 2.2)

        # Corner boards & frieze board
        if L > 2.0:
            f.box(TRIM, 0.0, 0.14, z0, H, 0.0, 0.02, bottom=True)
            f.box(TRIM, L - 0.14, L, z0, H, 0.0, 0.02, bottom=True)
        f.box(TRIM, 0.0, L, H - 0.18, H, 0.0, 0.025, bottom=True)

        has_gar = (i == gar_edge and L >= 5.6 and p.area >= 105)
        has_door = (i == door_edge and L >= 4.2)
        if has_gar and has_door and L >= 9.6:
            # Combined front facade: 2-car garage on one side, entry + windows on the other
            gar_left = bool(bid % 2)
            gu0, gu1 = (0.55, 5.35) if gar_left else (L - 5.35, L - 0.55)
            du = (gu1 + 1.8) if gar_left else (gu0 - 1.8)
            # Ground floor with garage opening
            gh = (gu0, gu1, z0 + 0.02, z0 + 2.26)
            f.cell(wmat, 0, L, z0, z0 + fh, gh, atlas=False, sc=2.4)
            f.box(TRIM, gu0 - 0.09, gu1 + 0.09, z0, z0 + 2.34, 0.0, 0.03, bottom=True)
            f.q(('garage', '#f3f1eb', 0.5),
                [(gu0, z0 + 0.02, -0.06), (gu1, z0 + 0.02, -0.06), (gu1, z0 + 2.26, -0.06), (gu0, z0 + 2.26, -0.06)],
                [(0, 1), (1, 1), (1, 0), (0, 0)])
            for rev_q in ([(gu0, z0 + 0.02, 0), (gu0, z0 + 0.02, -0.06), (gu0, z0 + 2.26, -0.06), (gu0, z0 + 2.26, 0)],
                          [(gu1, z0 + 0.02, -0.06), (gu1, z0 + 0.02, 0), (gu1, z0 + 2.26, 0), (gu1, z0 + 2.26, -0.06)],
                          [(gu0, z0 + 2.26, -0.06), (gu1, z0 + 2.26, -0.06), (gu1, z0 + 2.26, 0), (gu0, z0 + 2.26, 0)],
                          [(gu0, z0 + 0.02, 0), (gu1, z0 + 0.02, 0), (gu1, z0 + 0.02, -0.06), (gu0, z0 + 0.02, -0.06)]):
                f.q(TRIM, rev_q, [(0, 0), (0.1, 0), (0.1, 1), (0, 1)])
            _entry_door_stoop(f, du, z0, zb, door_col, porch=(L > 13.0 and rng.random() < 0.35), roof_mat=roof_mat)
            # Remaining ground floor window if wide enough
            rem0, rem1 = (du + 1.4, L - 0.5) if gar_left else (0.5, du - 1.4)
            if rem1 - rem0 > 2.0:
                wm = (rem0 + rem1) * 0.5
                f.rect(('paint', '#222830', 0.2), wm - 0.48, wm + 0.48, z0 + 0.72, z0 + 2.18, 0.03)
                _colonial_window(f, wm - 0.52, wm + 0.52, z0 + 0.70, z0 + 2.20, shut_col, True)
            # Upper floor(s)
            if nfl >= 2:
                for fl in range(1, nfl):
                    zf = z0 + fl * fh
                    k = max(2, round(L / 3.4))
                    for j in range(k):
                        u0, u1 = j * L / k, (j + 1) * L / k
                        m = (u0 + u1) * 0.5
                        wh = (m - 0.52, m + 0.52, zf + 0.65, zf + 2.15)
                        f.cell(wmat, u0, u1, zf, zf + fh, wh, atlas=False, sc=2.4)
                        _colonial_window(f, *wh, shut_col, True)
            f.rect(wmat, 0, L, z0 + nfl * fh, H, 0, 2.4)
            continue

        if has_gar:
            gu0, gu1 = max(0.45, L * 0.5 - 2.4), min(L - 0.45, L * 0.5 + 2.4)
            gh = (gu0, gu1, z0 + 0.02, z0 + 2.26)
            f.cell(wmat, 0, L, z0, z0 + fh, gh, atlas=False, sc=2.4)
            f.box(TRIM, gu0 - 0.09, gu1 + 0.09, z0, z0 + 2.34, 0.0, 0.03, bottom=True)
            f.q(('garage', '#f3f1eb', 0.5),
                [(gu0, z0 + 0.02, -0.06), (gu1, z0 + 0.02, -0.06), (gu1, z0 + 2.26, -0.06), (gu0, z0 + 2.26, -0.06)],
                [(0, 1), (1, 1), (1, 0), (0, 0)])
            for rev_q in ([(gu0, z0 + 0.02, 0), (gu0, z0 + 0.02, -0.06), (gu0, z0 + 2.26, -0.06), (gu0, z0 + 2.26, 0)],
                          [(gu1, z0 + 0.02, -0.06), (gu1, z0 + 0.02, 0), (gu1, z0 + 2.26, 0), (gu1, z0 + 2.26, -0.06)],
                          [(gu0, z0 + 2.26, -0.06), (gu1, z0 + 2.26, -0.06), (gu1, z0 + 2.26, 0), (gu0, z0 + 2.26, 0)],
                          [(gu0, z0 + 0.02, 0), (gu1, z0 + 0.02, 0), (gu1, z0 + 0.02, -0.06), (gu0, z0 + 0.02, -0.06)]):
                f.q(TRIM, rev_q, [(0, 0), (0.1, 0), (0.1, 1), (0, 1)])
            for fl in range(1, nfl):
                zf = z0 + fl * fh
                k = max(1, round(L / 3.5))
                for j in range(k):
                    u0, u1 = j * L / k, (j + 1) * L / k
                    m = (u0 + u1) * 0.5
                    wh = (m - 0.52, m + 0.52, zf + 0.65, zf + 2.15)
                    f.cell(wmat, u0, u1, zf, zf + fh, wh, atlas=False, sc=2.4)
                    _colonial_window(f, *wh, shut_col, True)
            f.rect(wmat, 0, L, z0 + nfl * fh, H, 0, 2.4)
            continue

        # Standard windowed residential wall (with optional entry door on door_edge)
        k = max(1, round(L / 3.6)) if L >= 2.8 else 0
        if k == 0:
            f.rect(wmat, 0, L, z0, H, 0, 2.4)
            continue
        door_bay = k // 2 if has_door else -1
        for fl in range(nfl):
            zf = z0 + fl * fh
            for j in range(k):
                u0, u1 = j * L / k, (j + 1) * L / k
                m = (u0 + u1) * 0.5
                if fl == 0 and j == door_bay:
                    f.cell(wmat, u0, u1, zf, zf + fh, None, atlas=False, sc=2.4)
                    _entry_door_stoop(f, m, z0, zb, door_col, porch=(L > 9.5 and rng.random() < 0.4), roof_mat=roof_mat)
                else:
                    hw = min(0.54, (u1 - u0) * 0.5 - 0.32)
                    if hw < 0.30:
                        f.cell(wmat, u0, u1, zf, zf + fh, None, atlas=False, sc=2.4)
                    else:
                        wh = (m - hw, m + hw, zf + 0.68, zf + 2.16)
                        f.cell(wmat, u0, u1, zf, zf + fh, wh, atlas=False, sc=2.4)
                        _colonial_window(f, *wh, shut_col, is_front_dir)
        f.rect(wmat, 0, L, z0 + nfl * fh, H, 0, 2.4)

    # Pitched roof: side-gabled (70%) or hipped (30%), plus cross-gable on projecting front wing & Colonial dormers
    rc, ru_v, rv_v, rL, rW = _rect_axes(p)
    pitch = 0.56 if nfl >= 2 else 0.46
    z_ridge = H + min(rW * 0.5 * pitch, 4.3)
    use_hip = rng.random() < 0.28
    if use_hip:
        hip_box(S, node, rc, H - 0.04, z_ridge, roof_mat, ov=0.38)
    else:
        gable_box(S, node, rc, H - 0.04, z_ridge, roof_mat, ov_eave=0.38, ov_gable=0.28, gable_mat=wall_mat)
        # Add 2-3 Colonial front dormers on ~45% of side-gabled houses when a long eave faces the street
        if front_n is not None and rng.random() < 0.48:
            for e_a, e_b in ((rc[0], rc[1]), (rc[2], rc[3])):
                ed = e_b - e_a
                en = np.array([ed[1], -ed[0]]) / max(float(np.hypot(*ed)), 1e-6)
                if np.dot(en, front_n) > 0.65:
                    add_dormers(S, node, e_a, e_b, H - 0.04, z_ridge, rW * 0.5, roof_mat, rng,
                                count=3 if rL > 13.5 else 2)
                    break

    # Cross-gable over a projecting front wing (e.g. garage or Palladian foyer wing)
    if gar_edge != door_edge or (len(c) >= 6 and rng.random() < 0.65):
        ga, gb = edges[gar_edge]
        gL = float(np.hypot(*(gb - ga)))
        if 4.8 <= gL <= 9.5:
            gu = (gb - ga) / gL
            gn = np.array([gu[1], -gu[0]])  # outward
            gin = -gn
            gd = min(rW * 0.68, 7.2)
            # Base rectangle with ridge perpendicular to ga->gb (gable triangle faces gn!)
            # Long edges run along gin: [gb, gb + gin*gd, ga + gin*gd, ga] -> check CCW:
            # u_long = gin = (-gu_y, gu_x); v_short = ga - gb = -gL*gu = (-gu_x, -gu_y)*gL -> cross2(gin, -gu) = gu_y*gu_y + gu_x*gu_x = +1 (CCW!)
            cg = np.array([gb, gb + gin * gd, ga + gin * gd, ga])
            gz_top = min(z_ridge - 0.12, H + gL * 0.5 * 0.54)
            if gz_top > H + 1.0:
                gable_box(S, node, cg, H - 0.03, gz_top, roof_mat, ov_eave=0.26, ov_gable=0.26, gable_mat=front_mat)

    S.extras[node] = dict(osm_id=bid, number=tags.get('addr:housenumber', ''), name=tags.get('name', ''))


def terrace(S, bid, tags, p, others=()):
    """Colonial / Federal 3-storey attached townhome row:
    - Type-A garage courts:
      3 full storeys, ground-floor 1-car white sectional garage doors (~80% of units) + raised stair stoops (~20%),
      2nd-floor projected white box/bay windows, front-facing triangular cross-gables, rear wood decks & backyard privacy fences.
    - Type-B curb-parking courts:
      2.5-3 storey rows over raised stone basement plinth with Colonial front entry stoops."""
    rng = np.random.default_rng(bid % 2**32)
    node = f'terrace_{bid}'
    c = ring(p, 0.25)
    if len(c) < 3:
        return
    zb, zg = levels(p)

    rc, u_ax, v_ax, rL, rW = _rect_axes(p)
    single_unit = (p.area < 165 and rL < 16.5 and rW < 9.0)
    if single_unit:
        n_units = 1
        row_origin = rc[1]
        row_dir = v_ax
        row_len = rW
        depth_dir = -u_ax
        row_depth = rL
    else:
        n_units = max(2, int(round(rL / 6.4)))
        row_origin = rc[0]
        row_dir = u_ax
        row_len = rL
        depth_dir = v_ax
        row_depth = rW

    unit_w = row_len / n_units
    ritems = road_items()
    near_nm = min(ritems, key=lambda q: q[1].distance(p))[0] if ritems else ''
    is_garage_court = (not any(k in near_nm for k in CURB_PARKING_COURTS)) and unit_w >= 4.9

    if is_garage_court:
        z0 = zg + 0.16
        fh = 2.66
        nfl = 3
        H_base = z0 + 3 * fh + 0.14
    else:
        z0 = zg + 0.92
        fh = 2.75
        nfl = 2
        H_base = z0 + 2 * fh + 0.16

    # Townhome unit palettes (alternating brick & siding, black/green/burgundy shutters, varied slate/pewter/brown roofs)
    UNIT_STYLES = [
        (('brick', '#9c503e'), '#262b30', '#62686e', '#592629', 0.00),
        (('siding', '#e8e3d6'), '#253c2f', '#6d7378', '#294436', 0.24),
        (('siding', '#cfc9bc'), '#6b2528', '#585e64', '#5c2628', 0.06),
        (('brick', '#8a4637'), '#2a3846', '#726c63', '#352623', 0.20),
        (('siding', '#c5ccd0'), '#242930', '#64696e', '#283645', 0.00),
        (('siding', '#c3c9be'), '#682729', '#735a4c', '#4a2929', 0.18),
    ]
    base_shift = int(rng.integers(len(UNIT_STYLES)))
    ustyles = [UNIT_STYLES[(base_shift + k) % len(UNIT_STYLES)] for k in range(n_units)]
    brick_base = ('brick', '#934c3b')

    # Find which side of the row faces the street / parking court
    ru = roads_u()
    n_side0 = np.array([row_dir[1], -row_dir[0]])
    mid_c = np.array(p.centroid.coords[0])
    d0 = ru.distance(Point(*(mid_c + n_side0 * (row_depth * 0.5 + 6.0)))) if not ru.is_empty else 10.0
    d1 = ru.distance(Point(*(mid_c - n_side0 * (row_depth * 0.5 + 6.0)))) if not ru.is_empty else 20.0
    front_n = n_side0 if d0 <= d1 else -n_side0

    def unit_at(xy):
        s = float(np.dot(xy - row_origin, row_dir))
        return int(np.clip(math.floor(s / max(unit_w, 0.1)), 0, n_units - 1))

    def unit_has_garage(ui):
        return is_garage_court and ((bid + ui) % 5 != 4)

    edges = [(c[i], c[(i + 1) % len(c)]) for i in range(len(c))]
    for a, b in edges:
        if np.hypot(*(b - a)) < 0.08:
            continue
        f = Face(S, node, a, b, rng)
        L = f.L
        is_front = np.dot(f.n, front_n) > 0.65
        is_back = np.dot(f.n, -front_n) > 0.65
        if (is_front or is_back) and n_units > 1 and L > unit_w * 1.3:
            s_a = float(np.dot(a - row_origin, row_dir))
            s_b = float(np.dot(b - row_origin, row_dir))
            cuts = [0.0, L]
            for ku in range(1, n_units):
                sk = ku * unit_w
                if (s_a < sk < s_b) or (s_b < sk < s_a):
                    uc = abs(sk - s_a) / max(abs(s_b - s_a), 1e-6) * L
                    if 0.75 < uc < L - 0.75:
                        cuts.append(uc)
            cuts = sorted(set(round(v, 4) for v in cuts))
            segs = [(cuts[j], cuts[j + 1]) for j in range(len(cuts) - 1)]
        else:
            segs = [(0.0, L)]

        for u0, u1 in segs:
            segL = u1 - u0
            ui = unit_at(a + f.d * ((u0 + u1) * 0.5))
            wmat, shut_col, rhex, dcol, _dz = ustyles[ui]
            rmat_u = ('shingle', rhex, 0.82)
            Hu = H_base
            f.rect(FOUNDATION, u0, u1, zb, z0, 0, 2.2)
            if segL > 2.5:
                f.box(TRIM, u0, u0 + 0.11, z0, Hu, 0.0, 0.025, bottom=True)
            f.box(TRIM, u0, u1, Hu - 0.18, Hu, 0.0, 0.025, bottom=True)

            if segL < 2.4:
                f.rect(wmat, u0, u1, z0, Hu, 0, 2.4)
                continue

            # --- FRONT FACADE ON 3-STOREY GARAGE TOWNHOME COURTS ---
            if is_front and is_garage_court and segL >= 3.6:
                gmat = wmat if wmat[0] == 'brick' else brick_base
                has_gar = unit_has_garage(ui)
                # Compute garage & door intervals in world row_dir coordinates so left/right matches streets_yards.py exactly!
                s_u0 = ui * unit_w
                s_u1 = (ui + 1) * unit_w
                gar_low_s = ((bid + ui) % 2 == 0)
                gw = min(2.65, segL * 0.46)
                if gar_low_s:
                    gs0, gs1 = s_u0 + 0.42, s_u0 + 0.42 + gw
                    ds_c = min(s_u1 - 0.72, gs1 + 1.12)
                else:
                    gs0, gs1 = s_u1 - 0.42 - gw, s_u1 - 0.42
                    ds_c = max(s_u0 + 0.72, gs0 - 1.12)
                p_g0 = row_origin + row_dir * gs0
                p_g1 = row_origin + row_dir * gs1
                p_dc = row_origin + row_dir * ds_c
                gu_a = float(np.dot(p_g0 - a, f.d))
                gu_b = float(np.dot(p_g1 - a, f.d))
                gu0 = max(u0 + 0.25, min(gu_a, gu_b))
                gu1 = min(u1 - 0.25, max(gu_a, gu_b))
                du = float(np.clip(np.dot(p_dc - a, f.d), u0 + 0.65, u1 - 0.65))

                if has_gar and (gu1 - gu0) >= 2.1:
                    gh = (gu0, gu1, z0 + 0.02, z0 + 2.16)
                    f.cell(gmat, u0, u1, z0, z0 + fh, gh, atlas=False, sc=2.4)
                    f.box(TRIM, gu0 - 0.08, gu1 + 0.08, z0, z0 + 2.24, 0.0, 0.03, bottom=True)
                    f.q(('garage', '#f4f2ec', 0.5),
                        [(gu0, z0 + 0.02, -0.06), (gu1, z0 + 0.02, -0.06), (gu1, z0 + 2.16, -0.06), (gu0, z0 + 2.16, -0.06)],
                        [(0, 1), (1, 1), (1, 0), (0, 0)])
                    for rev_q in ([(gu0, z0 + 0.02, 0), (gu0, z0 + 0.02, -0.06), (gu0, z0 + 2.16, -0.06), (gu0, z0 + 2.16, 0)],
                                  [(gu1, z0 + 0.02, -0.06), (gu1, z0 + 0.02, 0), (gu1, z0 + 2.16, 0), (gu1, z0 + 2.16, -0.06)],
                                  [(gu0, z0 + 2.16, -0.06), (gu1, z0 + 2.16, -0.06), (gu1, z0 + 2.16, 0), (gu0, z0 + 2.16, 0)],
                                  [(gu0, z0 + 0.02, 0), (gu1, z0 + 0.02, 0), (gu1, z0 + 0.02, -0.06), (gu0, z0 + 0.02, -0.06)]):
                        f.q(TRIM, rev_q, [(0, 0), (0.1, 0), (0.1, 1), (0, 1)])
                    # Ground-floor Colonial front entry door + threshold stoop beside garage
                    dw = 0.88
                    if abs(du - (gu0 + gu1) * 0.5) > gw * 0.5 + 0.45:
                        f.box(('concrete', '#c8c3b8'), max(u0 + 0.1, du - 0.62), min(u1 - 0.1, du + 0.62), zb, z0 + 0.04, 0.0, 0.85, bottom=True)
                        f.box(TRIM, du - dw * 0.5 - 0.12, du + dw * 0.5 + 0.12, z0 + 0.02, z0 + 2.28, 0.0, 0.035, bottom=True)
                        f.rect(('paint', dcol, 0.45), du - dw * 0.5 + 0.03, du + dw * 0.5 - 0.03, z0 + 0.04, z0 + 1.98, 0.04)
                        f.glaze('win_us', (4, 2), du - dw * 0.5 + 0.03, du + dw * 0.5 - 0.03, z0 + 2.01, z0 + 2.22, 0.04, k=1)
                else:
                    # Non-garage accent townhome unit: brick ground floor + raised exterior stair stoop
                    wm = (gu0 + gu1) * 0.5
                    wh0 = (wm - 0.48, wm + 0.48, z0 + 0.72, z0 + 2.06)
                    f.cell(gmat, u0, u1, z0, z0 + fh, wh0, atlas=False, sc=2.4)
                    _colonial_window(f, *wh0, shut_col, True)
                    f.box(gmat, max(u0 + 0.12, du - 0.72), min(u1 - 0.12, du + 0.72), zb, z0 + 1.38, 0.0, 1.10, bottom=True)
                    for st_i in range(5):
                        f.box(('concrete', '#b8b3a8'), max(u0 + 0.16, du - 0.62), min(u1 - 0.16, du + 0.62),
                              zb, z0 + 1.38 - 0.25 * (st_i + 1), 1.10 + 0.25 * st_i, 1.10 + 0.25 * (st_i + 1), bottom=True)
                    # Black iron stair handrail posts
                    rail_m = ('paint', '#202428', 0.45)
                    for rx in (max(u0 + 0.18, du - 0.60), min(u1 - 0.18, du + 0.60)):
                        f.box(rail_m, rx - 0.02, rx + 0.02, z0 + 1.38, z0 + 2.22, 1.02, 1.06, bottom=True)
                        f.box(rail_m, rx - 0.02, rx + 0.02, z0 + 0.15, z0 + 1.05, 2.22, 2.26, bottom=True)

                # Upper 2 living storeys (Floor 1 & Floor 2)
                for fl in (1, 2):
                    zf = z0 + fl * fh
                    for bj in range(2):
                        bu0 = u0 + bj * segL * 0.5
                        bu1 = u0 + (bj + 1) * segL * 0.5
                        bm = (bu0 + bu1) * 0.5
                        over_gar = abs(bm - (gu0 + gu1) * 0.5) < segL * 0.28
                        if fl == 1 and not has_gar and not over_gar:
                            # Raised front entry door at top of exterior stairs
                            f.cell(wmat, bu0, bu1, zf, zf + fh, None, atlas=False, sc=2.4)
                            dw = 0.88
                            f.box(TRIM, bm - dw * 0.5 - 0.13, bm + dw * 0.5 + 0.13, z0 + 1.38, z0 + 3.68, 0.0, 0.04, bottom=True)
                            f.rect(('paint', dcol, 0.45), bm - dw * 0.5 + 0.03, bm + dw * 0.5 - 0.03, z0 + 1.40, z0 + 3.34, 0.045)
                            f.glaze('win_us', (4, 2), bm - dw * 0.5 + 0.03, bm + dw * 0.5 - 0.03, z0 + 3.38, z0 + 3.60, 0.045, k=1)
                        elif fl == 1 and has_gar and over_gar and ((bid + ui) % 2 == 0) and (bu1 - bu0) >= 2.2:
                            # Projected white 2nd-floor Colonial box/bay window over garage
                            f.cell(wmat, bu0, bu1, zf, zf + fh, None, atlas=False, sc=2.4)
                            bw_h = min(0.84, (bu1 - bu0) * 0.5 - 0.18)
                            f.box(TRIM, bm - bw_h, bm + bw_h, zf + 0.38, zf + 2.24, 0.0, 0.34, bottom=True)
                            f.box(rmat_u, bm - bw_h - 0.05, bm + bw_h + 0.05, zf + 2.24, zf + 2.38, 0.0, 0.38, bottom=True)
                            for p_idx in (-1, 0, 1):
                                pw0 = bm + (p_idx - 0.42) * (bw_h * 0.64)
                                pw1 = bm + (p_idx + 0.42) * (bw_h * 0.64)
                                f.glaze('win_us', (4, 2), pw0, pw1, zf + 0.52, zf + 2.10, 0.345, k=(bid + ui + p_idx) % 8)
                        else:
                            hw = min(0.54, (bu1 - bu0) * 0.5 - 0.24)
                            wh = (bm - hw, bm + hw, zf + 0.58, zf + 2.08)
                            f.cell(wmat, bu0, bu1, zf, zf + fh, wh, atlas=False, sc=2.4)
                            _colonial_window(f, *wh, shut_col or '#2a2e33', True)
                f.rect(wmat, u0, u1, z0 + 3 * fh, Hu, 0, 2.4)
                continue

            # --- REAR FACADE ON 3-STOREY TOWNHOMES ---
            if is_back and is_garage_court and segL >= 4.4:
                for fl in range(3):
                    zf = z0 + fl * fh
                    for bj in range(2):
                        bu0 = u0 + bj * segL * 0.5
                        bu1 = u0 + (bj + 1) * segL * 0.5
                        bm = (bu0 + bu1) * 0.5
                        hw = min(0.56, (bu1 - bu0) * 0.5 - 0.24)
                        z_lo = (zf + 0.12) if (fl == 1 and bj == 0) else (zf + 0.58)
                        wh = (bm - hw, bm + hw, z_lo, zf + 2.08)
                        f.cell(wmat, bu0, bu1, zf, zf + fh, wh, atlas=False, sc=2.4)
                        _colonial_window(f, *wh, shut_col, False)
                f.rect(wmat, u0, u1, z0 + 3 * fh, Hu, 0, 2.4)
                # Elevated 2nd-floor pressure-treated wooden deck on ~70% of units
                if (bid + ui) % 3 != 2:
                    deck_m = ('siding', '#8b6d50')
                    du0, du1 = u0 + 0.45, min(u1 - 0.45, u0 + segL * 0.72)
                    zd = z0 + fh
                    dd = 2.10
                    if du1 - du0 >= 2.2:
                        f.box(deck_m, du0, du1, zd - 0.14, zd + 0.02, 0.0, dd, bottom=True)
                        f.box(deck_m, du0 + 0.08, du0 + 0.22, zb, zd - 0.14, dd - 0.24, dd - 0.10, bottom=True)
                        f.box(deck_m, du1 - 0.22, du1 - 0.08, zb, zd - 0.14, dd - 0.24, dd - 0.10, bottom=True)
                        # Front & side wooden top rails + mid rails
                        for rz0, rz1 in ((zd + 0.88, zd + 0.96), (zd + 0.44, zd + 0.50)):
                            f.box(deck_m, du0, du1, rz0, rz1, dd - 0.08, dd, bottom=True)
                            f.box(deck_m, du0, du0 + 0.08, rz0, rz1, 0.0, dd - 0.08, bottom=True)
                            f.box(deck_m, du1 - 0.08, du1, rz0, rz1, 0.0, dd - 0.08, bottom=True)
                        for px in np.linspace(du0 + 0.06, du1 - 0.06, max(4, int((du1 - du0) / 0.55))):
                            f.box(deck_m, px - 0.03, px + 0.03, zd + 0.02, zd + 0.88, dd - 0.07, dd - 0.01, bottom=True)
                continue

            # --- TYPE-B CURB-PARKING TOWNHOMES & SIDE GABLE WALLS ---
            nbays = 2 if segL < 7.8 else max(2, round(segL / 3.3))
            for fl in range(nfl):
                zf = z0 + fl * fh
                for bj in range(nbays):
                    bu0 = u0 + bj * segL / nbays
                    bu1 = u0 + (bj + 1) * segL / nbays
                    bm = (bu0 + bu1) * 0.5
                    if is_front and fl == 0 and bj == 0 and segL >= 4.0:
                        f.cell(wmat, bu0, bu1, zf, zf + fh, None, atlas=False, sc=2.4)
                        dw = 0.96
                        f.box(('concrete', '#b5b0a6'), max(u0 + 0.1, bm - 0.78), min(u1 - 0.1, bm + 0.78), zb, z0 + 0.02, 0.0, 1.05, bottom=True)
                        for st_i in range(3):
                            f.box(('concrete', '#a5a096'), max(u0 + 0.15, bm - 0.68), min(u1 - 0.15, bm + 0.68),
                                  zb, z0 - 0.22 * (st_i + 1), 1.05 + 0.28 * st_i, 1.05 + 0.28 * (st_i + 1), bottom=True)
                        f.box(TRIM, bm - dw * 0.5 - 0.15, bm + dw * 0.5 + 0.15, z0, z0 + 2.42, 0.0, 0.04, bottom=True)
                        f.rect(('paint', dcol, 0.45), bm - dw * 0.5 + 0.04, bm + dw * 0.5 - 0.04, z0 + 0.02, z0 + 2.04, 0.045)
                        f.glaze('win_us', (4, 2), bm - dw * 0.5 + 0.04, bm + dw * 0.5 - 0.04, z0 + 2.08, z0 + 2.34, 0.045, k=1)
                    else:
                        hw = min(0.56 if bj > 0 else 0.48, (bu1 - bu0) * 0.5 - 0.22)
                        if hw < 0.28 or (not is_front and not is_back and bj > 0):
                            f.cell(wmat, u0 if nbays == 1 else bu0, bu1, zf, zf + fh, None, atlas=False, sc=2.4)
                        else:
                            wh = (bm - hw, bm + hw, zf + 0.62, zf + 2.12)
                            f.cell(wmat, bu0, bu1, zf, zf + fh, wh, atlas=False, sc=2.4)
                            _colonial_window(f, *wh, shut_col or '#2f3438', bool(shut_col and is_front))
            f.rect(wmat, u0, u1, z0 + nfl * fh, Hu, 0, 2.4)

    # Seal ceiling plane over irregular projections so eaves are 100% closed from every angle
    flat(S, node, Polygon(c), H_base - 0.02, SOFFIT, up=True)
    flat(S, node, Polygon(c), H_base - 0.04, SOFFIT, up=False)

    # Pitched side-gabled roof per unit with staggered ridge height + front-facing triangular cross-gable peaks
    for ui in range(n_units):
        wmat, shut_col, rhex, dcol, dz = ustyles[ui]
        rmat = ('shingle', rhex, 0.82)
        a0 = row_origin + row_dir * (ui * unit_w)
        a1 = row_origin + row_dir * ((ui + 1) * unit_w)
        cr = row_dir[0] * depth_dir[1] - row_dir[1] * depth_dir[0]
        if cr > 0:
            uc_rect = np.array([a0, a1, a1 + depth_dir * row_depth, a0 + depth_dir * row_depth])
        else:
            uc_rect = np.array([a1, a0, a0 + depth_dir * row_depth, a1 + depth_dir * row_depth])
        zr = H_base + min(row_depth * 0.5 * 0.52, 3.3) + dz * 1.25
        ov_g = 0.24 if (ui == 0 or ui == n_units - 1) else 0.14
        gable_box(S, node, uc_rect, H_base - 0.04, zr, rmat, ov_eave=0.36, ov_gable=ov_g, gable_mat=wmat, vent=(ui in (0, n_units - 1)))

        # Alternating units get a full unit-width front-facing triangular Colonial cross-gable peak!
        if ((ui + bid) % 2 == 1) and unit_w >= 5.0:
            for ea, eb in ((uc_rect[0], uc_rect[1]), (uc_rect[2], uc_rect[3])):
                ed = eb - ea
                eL = float(np.hypot(*ed))
                en = np.array([ed[1], -ed[0]]) / max(eL, 1e-6)
                if np.dot(en, front_n) > 0.65:
                    in_n = -en
                    gd = min(row_depth * 0.66, 7.8)
                    cg = np.array([eb, eb + in_n * gd, ea + in_n * gd, ea])
                    gz_top = min(zr + 0.08, H_base + unit_w * 0.5 * 0.56)
                    if gz_top > H_base + 1.15:
                        gable_box(S, node, cg, H_base - 0.03, gz_top, rmat, ov_eave=0.20, ov_gable=0.28, gable_mat=wmat, vent=True)
                    break

    # Backyard wooden privacy fences behind townhome rows (visible across satellite & Street View step_154, step_158!)
    if n_units >= 2:
        back_n = -front_n
        back_center_probe = Point(*(mid_c + back_n * (row_depth * 0.5 + 3.8)))
        if (ru.is_empty or ru.distance(back_center_probe) > 4.2) and all(q.distance(back_center_probe) > 2.5 for q, _ in others):
            fence_m = ('siding', '#8f745a', 0.80, 'ds')
            # Identify rear corner line along row_origin..row_origin+row_len
            c0_mid = row_origin + row_dir * (row_len * 0.5)
            c1_mid = c0_mid + depth_dir * row_depth
            rear_base = c1_mid - row_dir * (row_len * 0.5) if np.dot(depth_dir, back_n) > 0 else row_origin
            fy_depth = 5.4
            def _fseg(p_a, p_b):
                za = float(ground.H(p_a[0], p_a[1])) + ground.KERB
                zb_f = float(ground.H(p_b[0], p_b[1])) + ground.KERB
                Ls = float(np.hypot(*(p_b - p_a)))
                if Ls < 0.3:
                    return
                S.add('yard_fences', fence_m,
                      [(*p_a, za - 0.05), (*p_b, zb_f - 0.05), (*p_b, zb_f + 1.78), (*p_a, za + 1.78)],
                      [(0, 0), (Ls / 1.8, 0), (Ls / 1.8, 1.0), (0, 1.0)])
            for ui in range(n_units):
                q0 = rear_base + row_dir * (ui * unit_w)
                q1 = rear_base + row_dir * ((ui + 1) * unit_w)
                qb0 = q0 + back_n * fy_depth
                qb1 = q1 + back_n * fy_depth
                if ground.EXT.buffer(-2).contains(Point(*qb0)) and ground.EXT.buffer(-2).contains(Point(*qb1)):
                    _fseg(qb0, qb1)
                    _fseg(q0 + back_n * 0.15, qb0)
                    if ui == n_units - 1:
                        _fseg(q1 + back_n * 0.15, qb1)

    S.extras[node] = dict(osm_id=bid, number=tags.get('addr:housenumber', ''), name=tags.get('name', ''))


def outbuilding(S, bid, tags, p):
    """Closed pitched-roof suburban backyard shed or detached garage (0 holes)."""
    rng = np.random.default_rng(bid % 2**32)
    node = f'shed_{bid}'
    c = ring(p, 0.15)
    if len(c) < 3:
        return
    zb, zg = levels(p)
    z0 = zg + 0.15
    H = z0 + (2.45 if p.area < 40 else 2.85)
    wmat, _, rhex, _ = HOUSE_PALETTES[int(rng.integers(len(HOUSE_PALETTES)))]
    for i in range(len(c)):
        a, b = c[i], c[(i + 1) % len(c)]
        if np.hypot(*(b - a)) < 0.05:
            continue
        f = Face(S, node, a, b, rng)
        f.rect(FOUNDATION, 0, f.L, zb, z0, 0, 2.0)
        f.rect(wmat, 0, f.L, z0, H, 0, 2.2)
        f.box(TRIM, 0, f.L, H - 0.12, H, 0.0, 0.02, bottom=True)
    rc, _, _, _, rW = _rect_axes(p)
    gable_box(S, node, rc, H - 0.03, H + min(rW * 0.5 * 0.45, 1.5), ('shingle', rhex, 0.82),
              ov_eave=0.20, ov_gable=0.18, gable_mat=wmat, vent=False)
    S.extras[node] = dict(osm_id=bid, number='', name='')


def garden_apartment(S, bid, tags, p):
    """3-to-2-storey garden apartment building:
    stacked stone ground floor, warm greige lap siding upper storeys, white columns/trim,
    dark shutters, ground-floor garage bays, hipped brown-gray roof with projecting front cross-gables."""
    rng = np.random.default_rng(bid % 2**32)
    num = tags.get('addr:housenumber', str(bid))
    node = f'garden_apt_{num}'
    while node in S.nodes:
        node += '+'
    zb, zg = levels(p)
    z0 = zg + 0.35
    fh = 3.05

    rc, u_ax, v_ax, rL, rW = _rect_axes(p)
    stone_m = ('stone', '#a99a86')
    sid_m = ('siding', '#cfccc3')
    roof_m = ('shingle', '#675d53', 0.82)
    shut_c = '#2e2b29'

    # Split footprint into 3-storey central core and 2-storey stepped end wings
    wing_l = min(9.4, rL * 0.21)
    cut_box_l = Polygon([rc[0] - u_ax * 4 - v_ax * 6, rc[0] + u_ax * wing_l - v_ax * 6,
                         rc[3] + u_ax * wing_l + v_ax * 6, rc[3] - u_ax * 4 + v_ax * 6])
    cut_box_r = Polygon([rc[1] - u_ax * wing_l - v_ax * 6, rc[1] + u_ax * 4 - v_ax * 6,
                         rc[2] + u_ax * 4 + v_ax * 6, rc[2] - u_ax * wing_l + v_ax * 6])
    p_left = p.intersection(cut_box_l).buffer(0)
    p_right = p.intersection(cut_box_r).buffer(0)
    p_mid = p.difference(cut_box_l.union(cut_box_r)).buffer(0)

    parts = []
    for sub, nfl in ((p_mid, 3), (p_left, 2), (p_right, 2)):
        for g in shapely.get_parts(sub):
            if g.geom_type == 'Polygon' and g.area > 25:
                parts.append((g, nfl, z0 + nfl * fh + 0.18))
    if not parts:
        parts = [(p, 3, z0 + 3 * fh + 0.18)]

    for poly_part, nfl, H in parts:
        cp = ring(poly_part, 0.20)
        others = [g for g, _, _ in parts if g is not poly_part]
        others_3 = [g for g, fl_, _ in parts if g is not poly_part and fl_ >= 3]
        for i in range(len(cp)):
            a, b = cp[i], cp[(i + 1) % len(cp)]
            if np.hypot(*(b - a)) < 0.08:
                continue
            f = Face(S, node, a, b, rng)
            L = f.L
            mid_xy = (a + b) * 0.5 + f.n * 0.25
            in_any = any(g.contains(Point(*mid_xy)) for g in others)
            in_3 = any(g.contains(Point(*mid_xy)) for g in others_3)
            if in_3 or (nfl == 2 and in_any):
                if nfl == 2 and in_any:
                    f.rect(sid_m, 0, L, zb, H, 0, 2.4)
                continue
            if nfl == 3 and in_any:
                # Full-height closed step wall between 3-storey core and 2-storey end wing
                f.rect(sid_m, 0, L, zb, H, 0, 2.4)
                f.box(TRIM, 0, L, H - 0.20, H, 0.0, 0.03, bottom=True)
                continue

            # Full exterior facade: ground floor stacked stone, upper storeys warm greige siding
            f.rect(stone_m, 0, L, zb, z0, 0, 2.4)
            f.box(TRIM, 0.0, min(0.18, L * 0.2), z0, H, 0.0, 0.025, bottom=True)
            f.box(TRIM, max(0.0, L - 0.18), L, z0, H, 0.0, 0.025, bottom=True)
            f.box(TRIM, 0, L, z0 + fh - 0.10, z0 + fh + 0.08, 0.0, 0.04, bottom=True)  # white belly band above stone
            f.box(TRIM, 0, L, H - 0.22, H, 0.0, 0.03, bottom=True)

            k = max(1, round(L / 4.2))
            for fl in range(nfl):
                zf = z0 + fl * fh
                wmat = stone_m if fl == 0 else sid_m
                for j in range(k):
                    u0, u1 = j * L / k, (j + 1) * L / k
                    m = (u0 + u1) * 0.5
                    bw = u1 - u0
                    # Ground-floor single-car white garage door on end wings / alternate bays
                    if fl == 0 and bw >= 3.3 and ((nfl == 2 and j == k - 1) or (nfl == 3 and j % 3 == 1)):
                        gh = (m - 1.35, m + 1.35, z0 + 0.02, z0 + 2.22)
                        f.cell(wmat, u0, u1, zf, zf + fh, gh, atlas=False, sc=2.4)
                        f.box(TRIM, m - 1.44, m + 1.44, z0, z0 + 2.30, 0.0, 0.035, bottom=True)
                        f.q(('garage', '#f4f2ec', 0.5),
                            [(gh[0], gh[2], -0.05), (gh[1], gh[2], -0.05), (gh[1], gh[3], -0.05), (gh[0], gh[3], -0.05)],
                            [(0, 1), (0.5, 1), (0.5, 0), (0, 0)])
                        for rq in ([(gh[0], gh[2], 0), (gh[0], gh[2], -0.05), (gh[0], gh[3], -0.05), (gh[0], gh[3], 0)],
                                   [(gh[1], gh[2], -0.05), (gh[1], gh[2], 0), (gh[1], gh[3], 0), (gh[1], gh[3], -0.05)],
                                   [(gh[0], gh[3], -0.05), (gh[1], gh[3], -0.05), (gh[1], gh[3], 0), (gh[0], gh[3], 0)],
                                   [(gh[0], gh[2], 0), (gh[1], gh[2], 0), (gh[1], gh[2], -0.05), (gh[0], gh[2], -0.05)]):
                            f.q(TRIM, rq, [(0, 0), (0.1, 0), (0.1, 1), (0, 1)])
                        continue
                    # Twin open-air stairwell / balcony bay with paired white columns on long 3-storey faces
                    if nfl == 3 and L > 16 and j in (0, k - 1) and fl >= 1:
                        wh = (m - min(1.05, bw * 0.36), m + min(1.05, bw * 0.36), zf + 0.15, zf + 2.55)
                        f.cell(wmat, u0, u1, zf, zf + fh, wh, atlas=False, sc=2.4)
                        f.window(*wh, 'loggia', (4, 4), dep=0.35, rev='#dcd9d0', sill=False, ac=0)
                        for side_s in (-1, 1):
                            cu = m + side_s * (min(1.05, bw * 0.36) + 0.12)
                            f.box(TRIM, cu - 0.13, cu + 0.13, zf, zf + fh, 0.0, 0.16, bottom=True)
                        f.box(('paint', '#2c2b29', 0.5), wh[0], wh[1], zf + 0.15, zf + 1.02, -0.08, -0.02, bottom=True, back=True)
                        continue

                    hw = min(0.82, bw * 0.5 - 0.36)
                    if hw < 0.32:
                        f.cell(wmat, u0, u1, zf, zf + fh, None, atlas=False, sc=2.4)
                    else:
                        wh = (m - hw, m + hw, zf + 0.68, zf + 2.28)
                        f.cell(wmat, u0, u1, zf, zf + fh, wh, atlas=False, sc=2.4)
                        _colonial_window(f, *wh, shut_c, True)
            f.rect(sid_m, 0, L, z0 + nfl * fh, H, 0, 2.4)

        # Hipped main roof per volume + projecting front/rear pedimented cross-gables
        prc, pu, pv, pL, pW = _rect_axes(poly_part)
        zr = H + min(pW * 0.5 * 0.42, 4.1)
        hip_box(S, node, prc, H - 0.04, zr, roof_m, ov=0.42)
        if nfl == 3 and pL > 18:
            # 4 signature white-trimmed pedimented cross-gables along both long elevations
            for frac in (0.14, 0.38, 0.62, 0.86):
                gw = 4.4
                gc0 = prc[0] + pu * (pL * frac - gw * 0.5)
                gc1 = prc[0] + pu * (pL * frac + gw * 0.5)
                # Ridge runs across pv from front eave to back eave -> gable triangles on both front and back!
                cg = np.array([gc1, gc1 + pv * pW, gc0 + pv * pW, gc0])
                gable_box(S, node, cg, H - 0.02, H + 2.05, roof_m, ov_eave=0.22, ov_gable=0.45, gable_mat=sid_m, vent=True)

    S.extras[node] = dict(osm_id=bid, number=num, name=tags.get('name', ''))
