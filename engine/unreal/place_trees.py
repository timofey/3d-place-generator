"""Put the trees where they belong after importing a district GLB into Unreal Engine 5.

Works with every UE5 glTF import path (Content Browser StaticMeshes, File > Import Into Level / Interchange Scene Import,
combined or uncombined meshes, moved/rotated/scaled city actors, and multi-district UE5 projects):
1. Auto-detects which district GLB matches the open UE5 level (by AssetImportData and level mesh names, not just mtime).
2. Calibrates the exact 3D glTF -> Unreal World transform directly from the imported terrain/building meshes in the open
   level (automatically handling legacy (X,Z,Y) and UE5.3-5.6 Interchange (X,-Z,Y) / (-Z,X,Y) axis conversions, baked
   mesh pivots, and moved/rotated/scaled level actors).
3. Replaces any single origin trees or broken/sideways Interchange instanced tree components with a clean 'Trees' HISM
   actor (+ optional invisible trunk collision cylinders), scoped to the same Content Browser folder as the open level.

Run inside Unreal Editor with the level open:
  Tools > Execute Python Script... > engine/unreal/place_trees.py
Then File > Save All (or Ctrl+S). Safe to re-run after re-imports; undo with Ctrl+Z.
"""
import json, math, os, re, struct
try:
    import unreal
except ImportError:
    unreal = None

GLB = ''                 # leave empty to auto-match the district GLB open in the current level
SOLID_TRUNKS = True      # invisible cylinders you bump into; leaves never block
CULL_M = 0               # hide trees beyond this many metres (0 = never)
TRUNK = dict(poplar=.20, birch=.13, maple=.15, linden=.16, spruce=.16)      # radius in metres; thuja and shrub have none
LABEL = 'Trees'

_TREE_RE = re.compile(r'(?:^|_)(trees_(?:poplar|birch|maple|linden|spruce|thuja|shrub)_\d+)$', re.I)


def _clean(name):
    return re.sub(r'[^a-z0-9_]', '_', name.lower()).strip('_')


def canonical_tree_name(asset_name):
    m = _TREE_RE.search(asset_name)
    return m.group(1).lower() if m else None


def quat_rotate(q, v):
    """Rotate 3-vector v by quaternion q = (x, y, z, w) using Unreal FQuat::RotateVector convention."""
    qx, qy, qz, qw = q
    vx, vy, vz = v
    tx = 2.0 * (qy * vz - qz * vy)
    ty = 2.0 * (qz * vx - qx * vz)
    tz = 2.0 * (qx * vy - qy * vx)
    return (
        vx + qw * tx + (qy * tz - qz * ty),
        vy + qw * ty + (qz * tx - qx * tz),
        vz + qw * tz + (qx * ty - qy * tx),
    )


def read_glb_header(path):
    """Read only the JSON chunk of a GLB (~0.4 MB) without loading the multi-hundred-MB binary buffer."""
    with open(path, 'rb') as f:
        hdr = f.read(20)
        if len(hdr) < 20 or struct.unpack('<I', hdr[:4])[0] != 0x46546C67:
            raise RuntimeError(f'Not a valid GLB file: {path}')
        n = struct.unpack('<I', hdr[12:16])[0]
        J = json.loads(f.read(n))
    return J, 20 + n + 8


def read_glb_data(path):
    """Return (inst_dict, nontree_bboxes, tree_bboxes, total_bbox) in glTF metres (Y up)."""
    J, start = read_glb_header(path)
    nontree_bb = {}
    tree_bb = {}
    inst_nodes = []
    all_lo = [1e18, 1e18, 1e18]
    all_hi = [-1e18, -1e18, -1e18]

    for nd in J.get('nodes', ()):
        nm = nd.get('name', '')
        mi = nd.get('mesh')
        lo = hi = None
        nprims = 0
        if mi is not None and 0 <= mi < len(J.get('meshes', ())):
            prims = J['meshes'][mi].get('primitives', ())
            nprims = len(prims)
            mins = [J['accessors'][p['attributes']['POSITION']].get('min') for p in prims if 'POSITION' in p.get('attributes', {})]
            maxs = [J['accessors'][p['attributes']['POSITION']].get('max') for p in prims if 'POSITION' in p.get('attributes', {})]
            mins = [x for x in mins if x and len(x) == 3]
            maxs = [x for x in maxs if x and len(x) == 3]
            if mins and maxs:
                lo = tuple(float(min(x[k] for x in mins)) for k in range(3))
                hi = tuple(float(max(x[k] for x in maxs)) for k in range(3))
        ext = nd.get('extensions', {}).get('EXT_mesh_gpu_instancing')
        if ext:
            inst_nodes.append((nm, ext['attributes']))
            if lo and hi:
                tree_bb[nm] = (lo, hi, nprims)
        elif lo and hi:
            nontree_bb[nm] = (lo, hi)
            for k in range(3):
                all_lo[k] = min(all_lo[k], lo[k])
                all_hi[k] = max(all_hi[k], hi[k])

    inst = {}
    with open(path, 'rb') as f:
        for nm, attrs in inst_nodes:
            def rows(acc_idx):
                a = J['accessors'][acc_idx]
                v = J['bufferViews'][a['bufferView']]
                k = {'VEC3': 3, 'VEC4': 4}[a['type']]
                o = start + v.get('byteOffset', 0) + a.get('byteOffset', 0)
                f.seek(o)
                buf = f.read(4 * k * a['count'])
                vals = struct.unpack(f'<{k * a["count"]}f', buf)
                return [vals[j:j + k] for j in range(0, len(vals), k)]
            inst[nm] = list(zip(rows(attrs['TRANSLATION']), rows(attrs['ROTATION']), rows(attrs['SCALE'])))

    total_bb = (tuple(all_lo), tuple(all_hi)) if all_lo[0] < all_hi[0] else None
    return inst, nontree_bb, tree_bb, total_bb


def candidate_glbs():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    found = []
    for d, _, files in os.walk(os.path.join(root, 'districts')):
        for fn in files:
            if fn.endswith('.glb'):
                found.append(os.path.join(d, fn))
    return found


def find_glb(level_mesh_names=(), import_paths=()):
    if GLB:
        return GLB
    for ip in import_paths:
        if ip and ip.lower().endswith('.glb') and os.path.exists(ip):
            return os.path.abspath(ip)
    found = candidate_glbs()
    if not found:
        raise RuntimeError('No GLB found under districts/*/out/*.glb: set GLB at the top of place_trees.py')
    if len(found) == 1 or not level_mesh_names:
        return max(found, key=os.path.getmtime)

    lvl_clean = {_clean(x) for x in level_mesh_names}
    import_basenames = {os.path.basename(ip).lower() for ip in import_paths if ip}
    best_score = -1
    best_path = None
    for p in found:
        score = 0
        if os.path.basename(p).lower() in import_basenames:
            score += 100000
        dname = os.path.splitext(os.path.basename(p))[0].lower()
        if _clean(dname) in lvl_clean:
            score += 500
        try:
            J, _ = read_glb_header(p)
            for nd in J.get('nodes', ()):
                if 'EXT_mesh_gpu_instancing' in nd.get('extensions', {}):
                    continue
                nm = nd.get('name', '')
                if nm and not nm.startswith('ground_'):
                    if nm in level_mesh_names or _clean(nm) in lvl_clean:
                        score += 10
        except Exception:
            pass
        if score > best_score or (score == best_score and best_path and os.path.getmtime(p) > os.path.getmtime(best_path)):
            best_score = score
            best_path = p
    return best_path or max(found, key=os.path.getmtime)


def _solve_linear_4x4(A, B):
    """Solve 4x4 linear system A * X = B (B is 4x3) via Gaussian elimination with partial pivoting."""
    M = [list(A[i]) + list(B[i]) for i in range(4)]
    for col in range(4):
        piv = max(range(col, 4), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-9:
            return None
        M[col], M[piv] = M[piv], M[col]
        div = M[col][col]
        M[col] = [v / div for v in M[col]]
        for r in range(4):
            if r != col and abs(M[r][col]) > 1e-15:
                fac = M[r][col]
                M[r] = [M[r][k] - fac * M[col][k] for k in range(7)]
    return [M[i][4:7] for i in range(4)]


def _vnorm(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _vcross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _vdot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def solve_gltf_to_world(pairs, fallback_up=(0.0, 0.0, 1.0)):
    """Fit P_ue_cm = x * col_x + y * col_y + z * col_z + offset from >= 3 (gltf_m, ue_world_cm) correspondences.
    Orthogonalizes vertical col_y so vertical noise never shears tree heights."""
    if len(pairs) < 3:
        return None
    mg = [sum(p[0][k] for p in pairs) / len(pairs) for k in range(3)]
    mu = [sum(p[1][k] for p in pairs) / len(pairs) for k in range(3)]
    # Check horizontal rank
    sx2 = sum((p[0][0] - mg[0]) ** 2 for p in pairs)
    sz2 = sum((p[0][2] - mg[2]) ** 2 for p in pairs)
    sy2 = sum((p[0][1] - mg[1]) ** 2 for p in pairs)
    if sx2 < 25.0 or sz2 < 25.0:
        return None

    # Normal equations in centered coordinates; add tiny ridge on y so pancake-flat levels never go singular
    ATA = [[0.0] * 4 for _ in range(4)]
    ATB = [[0.0] * 3 for _ in range(4)]
    for g, u in pairs:
        row = (g[0] - mg[0], g[1] - mg[1], g[2] - mg[2], 1.0)
        du = (u[0] - mu[0], u[1] - mu[1], u[2] - mu[2])
        for i in range(4):
            for j in range(4):
                ATA[i][j] += row[i] * row[j]
            for k in range(3):
                ATB[i][k] += row[i] * du[k]
    ATA[1][1] += 1e-3
    sol = _solve_linear_4x4(ATA, ATB)
    if sol is None:
        return None

    col_x = tuple(sol[0])
    col_y_raw = tuple(sol[1])
    col_z = tuple(sol[2])
    nx, nz = _vnorm(col_x), _vnorm(col_z)
    if nx < 1.0 or nz < 1.0:
        return None

    # Enforce exact perpendicularity & uniform cm scale on the vertical glTF +Y (Up) column
    cr = _vcross(col_x, col_z)
    ncr = _vnorm(cr)
    if ncr < 1e-6:
        return None
    unit_perp = (cr[0] / ncr, cr[1] / ncr, cr[2] / ncr)
    avg_sc = 0.5 * (nx + nz)
    ref_up = col_y_raw if (sy2 > 4.0 and _vnorm(col_y_raw) > 20.0) else fallback_up
    sgn = 1.0 if _vdot(unit_perp, ref_up) >= 0.0 else -1.0
    col_y = (unit_perp[0] * sgn * avg_sc, unit_perp[1] * sgn * avg_sc, unit_perp[2] * sgn * avg_sc)

    offset = tuple(
        mu[k] - (col_x[k] * mg[0] + col_y[k] * mg[1] + col_z[k] * mg[2])
        for k in range(3)
    )
    errs = []
    for g, u in pairs:
        pred = tuple(col_x[k] * g[0] + col_y[k] * g[1] + col_z[k] * g[2] + offset[k] for k in range(3))
        errs.append(math.sqrt(sum((pred[k] - u[k]) ** 2 for k in range(3))))
    errs.sort()
    med_err = errs[len(errs) // 2]
    return col_x, col_y, col_z, offset, med_err


def solve_from_single_bbox(gltf_bb, sm_local_bb, comp_tf_fn):
    """Fallback when the entire city was imported with 'Combine Static Meshes = True' (only 1 mesh in level):
    matches asymmetric glTF (X, Y, Z) spans and centres against the combined StaticMesh local bounding box."""
    glo, ghi = gltf_bb
    ulo, uhi = sm_local_bb
    g_span = [ghi[k] - glo[k] for k in range(3)]
    g_mid = [(glo[k] + ghi[k]) * 0.5 for k in range(3)]
    u_span = [uhi[k] - ulo[k] for k in range(3)]
    u_mid = [(ulo[k] + uhi[k]) * 0.5 for k in range(3)]

    # Test the 4 standard horizontal glTF (X, Z) -> Unreal local (X, Y) mappings (with glTF +Y -> Unreal +Z)
    candidates = [
        ((100.0, 0.0, 0.0), (0.0, 0.0, 100.0), (0.0, 100.0, 0.0)),    # legacy UE glTF: (X, Z, Y)
        ((100.0, 0.0, 0.0), (0.0, 0.0, 100.0), (0.0, -100.0, 0.0)),   # right-to-left flip Z: (X, -Z, Y)
        ((0.0, 100.0, 0.0), (0.0, 0.0, 100.0), (-100.0, 0.0, 0.0)),   # Interchange -Z fwd, +X right: (-Z, X, Y)
        ((0.0, -100.0, 0.0), (0.0, 0.0, 100.0), (100.0, 0.0, 0.0)),   # (+Z, -X, Y)
    ]
    baked_pivot = all(abs(u_mid[k]) < 50.0 for k in range(3))
    best = None
    for cx, cy, cz in candidates:
        pred_span = [abs(cx[k]) * g_span[0] + abs(cy[k]) * g_span[1] + abs(cz[k]) * g_span[2] for k in range(3)]
        span_err = sum(abs(pred_span[k] - u_span[k]) for k in range(3))
        if baked_pivot:
            score = span_err
            loc_off = tuple(u_mid[k] - (cx[k] * g_mid[0] + cy[k] * g_mid[1] + cz[k] * g_mid[2]) for k in range(3))
        else:
            pred_mid = [cx[k] * g_mid[0] + cy[k] * g_mid[1] + cz[k] * g_mid[2] for k in range(3)]
            mid_err = sum(abs(pred_mid[k] - u_mid[k]) for k in range(3))
            score = span_err + mid_err * 2.0
            loc_off = (0.0, 0.0, 0.0)
        if best is None or score < best[0]:
            best = (score, cx, cy, cz, loc_off)

    _, cx, cy, cz, loc_off = best
    p0 = comp_tf_fn(loc_off)
    px = comp_tf_fn((loc_off[0] + cx[0], loc_off[1] + cx[1], loc_off[2] + cx[2]))
    py = comp_tf_fn((loc_off[0] + cy[0], loc_off[1] + cy[1], loc_off[2] + cy[2]))
    pz = comp_tf_fn((loc_off[0] + cz[0], loc_off[1] + cz[1], loc_off[2] + cz[2]))
    w_cx = tuple(px[k] - p0[k] for k in range(3))
    w_cy = tuple(py[k] - p0[k] for k in range(3))
    w_cz = tuple(pz[k] - p0[k] for k in range(3))
    return w_cx, w_cy, w_cz, p0, best[0]


def sm_bbox_cm(sm):
    try:
        bb = sm.get_bounding_box()
        return (float(bb.min.x), float(bb.min.y), float(bb.min.z)), (float(bb.max.x), float(bb.max.y), float(bb.max.z))
    except Exception:
        b = sm.get_bounds()
        o, e = b.origin, b.box_extent
        return (float(o.x - e.x), float(o.y - e.y), float(o.z - e.z)), (float(o.x + e.x), float(o.y + e.y), float(o.z + e.z))


def comp_world_tf(actor, comp):
    for fn in ('get_world_transform', 'k2_get_component_to_world'):
        if hasattr(comp, fn):
            return getattr(comp, fn)()
    return actor.get_actor_transform()


def tf_point_fn(tf):
    t = tf.translation
    s = tf.scale3d
    r = tf.rotation
    q = r.quaternion() if hasattr(r, 'quaternion') else r
    qt = (float(q.x), float(q.y), float(q.z), float(q.w))
    st = (float(s.x), float(s.y), float(s.z))
    tt = (float(t.x), float(t.y), float(t.z))
    def apply(p):
        rv = quat_rotate(qt, (p[0] * st[0], p[1] * st[1], p[2] * st[2]))
        return (rv[0] + tt[0], rv[1] + tt[1], rv[2] + tt[2])
    return apply


def import_filenames(sm):
    out = []
    try:
        aid = sm.get_editor_property('asset_import_data')
        if aid:
            if hasattr(aid, 'extract_filenames'):
                out += [str(x) for x in aid.extract_filenames() if x]
            elif hasattr(aid, 'get_first_filename'):
                fn = aid.get_first_filename()
                if fn:
                    out.append(str(fn))
    except Exception:
        pass
    return out


def tree_pivot_shift_cm(sm, gltf_tree_bb):
    """Detect if Unreal's importer baked/re-centered the tree StaticMesh's pivot away from trunk base (0,0,0)."""
    ulo, uhi = sm_bbox_cm(sm)
    dx, dy, dz = uhi[0] - ulo[0], uhi[1] - ulo[1], uhi[2] - ulo[2]
    z_is_up = dz >= max(dx, dy) * 0.75
    if not gltf_tree_bb:
        return (0.0, 0.0, 0.0), z_is_up
    glo, _ = gltf_tree_bb[:2]
    if z_is_up:
        exp_min_z = glo[1] * 100.0
        shift_z = ulo[2] - exp_min_z if abs(ulo[2] - exp_min_z) > 25.0 else 0.0
        cx, cy = (ulo[0] + uhi[0]) * 0.5, (ulo[1] + uhi[1]) * 0.5
        shift_x = cx if abs(cx) > max(40.0, dx * 0.35) else 0.0
        shift_y = cy if abs(cy) > max(40.0, dy * 0.35) else 0.0
        return (shift_x, shift_y, shift_z), True
    return (0.0, 0.0, 0.0), False


def build_instance_transforms(L, col_x, col_y, col_z, offset, sm_x0_angle=0.0, piv_shift=(0.0, 0.0, 0.0)):
    """Convert glTF [(t, q, s), ...] to Unreal world Transforms + trunk collision Transforms."""
    k_xy = 0.5 * (_vnorm(col_x) + _vnorm(col_z)) / 100.0
    k_z = _vnorm(col_y) / 100.0
    ny = max(_vnorm(col_y), 1e-9)
    up_u = (col_y[0] / ny, col_y[1] / ny, col_y[2] / ny)
    level_flat = abs(up_u[2] - 1.0) < 1e-3

    # Pre-extract tilt if user tilted the entire city plane away from horizontal
    if not level_flat:
        # Tilt quaternion sending (0,0,1) -> up_u
        cr = (-up_u[1], up_u[0], 0.0)
        d_z = max(-1.0, min(1.0, up_u[2]))
        qw_t = math.sqrt(max(0.0, (1.0 + d_z) * 0.5))
        if qw_t < 1e-6:
            q_tilt = (1.0, 0.0, 0.0, 0.0)
        else:
            s_t = 0.5 / qw_t
            q_tilt = (cr[0] * s_t, cr[1] * s_t, 0.0, qw_t)
    else:
        q_tilt = (0.0, 0.0, 0.0, 1.0)

    out_tf = []
    out_up_pos = []
    px, py, pz = piv_shift
    has_piv = (abs(px) + abs(py) + abs(pz)) > 1e-3

    for t, q, s in L:
        wx = col_x[0] * t[0] + col_y[0] * t[1] + col_z[0] * t[2] + offset[0]
        wy = col_x[1] * t[0] + col_y[1] * t[1] + col_z[1] * t[2] + offset[1]
        wz = col_x[2] * t[0] + col_y[2] * t[1] + col_z[2] * t[2] + offset[2]

        yaw_g = 2.0 * math.atan2(q[1], q[3])
        cg, sg = math.cos(yaw_g), math.sin(yaw_g)
        fx = cg * col_x[0] - sg * col_z[0]
        fy = cg * col_x[1] - sg * col_z[1]
        yaw_ue_rad = math.atan2(fy, fx) - sm_x0_angle
        sx_u = s[0] * k_xy
        sy_u = s[2] * k_xy
        sz_u = s[1] * k_z

        hy = yaw_ue_rad * 0.5
        qz_y, qw_y = math.sin(hy), math.cos(hy)
        if level_flat:
            qf = (0.0, 0.0, qz_y, qw_y)
            rot = unreal.Rotator(0.0, 0.0, math.degrees(yaw_ue_rad)) if False else unreal.Quat(0.0, 0.0, qz_y, qw_y).rotator()
        else:
            # Compose q_tilt * q_yaw
            tx, ty, tz, tw = q_tilt
            qf = (
                tw * 0.0 + tx * qw_y + ty * qz_y - tz * 0.0,
                tw * 0.0 - tx * qz_y + ty * qw_y + tz * 0.0,
                tw * qz_y + tx * 0.0 - ty * 0.0 + tz * qw_y,
                tw * qw_y - tx * 0.0 - ty * 0.0 - tz * qz_y,
            )
            rot = unreal.Quat(qf[0], qf[1], qf[2], qf[3]).rotator()

        if has_piv:
            dp = quat_rotate(qf, (px * sx_u, py * sy_u, pz * sz_u))
            wx -= dp[0]
            wy -= dp[1]
            wz -= dp[2]

        out_tf.append(unreal.Transform(
            location=unreal.Vector(wx, wy, wz),
            rotation=rot,
            scale=unreal.Vector(sx_u, sy_u, sz_u),
        ))
        out_up_pos.append((wx, wy, wz, rot))
    return out_tf, out_up_pos, up_u, k_xy, k_z


def add_component(actor, cls, name):
    sub = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    root = sub.k2_gather_subobject_data_for_instance(actor)[0]
    h, why = sub.add_new_subobject(unreal.AddNewSubobjectParams(parent_handle=root, new_class=cls))
    if str(why) != '':
        raise RuntimeError(f'{name}: {why}')
    sub.rename_subobject(h, unreal.Text(name))
    return unreal.SubobjectDataBlueprintFunctionLibrary.get_associated_object(sub.k2_find_subobject_data_from_handle(h))


def scan_open_level(acts):
    """Inspect all actors & StaticMeshComponents in the open UE5 level."""
    actors = acts.get_all_level_actors()
    old_holders = [a for a in actors if a.actor_has_tag('district_trees')]
    level_mesh_names = set()
    import_paths = []
    comp_entries = []  # (actor, comp, sm, sm_name)

    for a in actors:
        if a in old_holders:
            continue
        if hasattr(a, 'get_components_by_class'):
            comps = list(a.get_components_by_class(unreal.StaticMeshComponent))
        else:
            c = a.get_component_by_class(unreal.StaticMeshComponent)
            comps = [c] if c else []
        for comp in comps:
            sm = comp.get_editor_property('static_mesh')
            if not sm:
                continue
            nm = sm.get_name()
            level_mesh_names.add(nm)
            if len(import_paths) < 12 and not canonical_tree_name(nm):
                import_paths += import_filenames(sm)
            comp_entries.append((a, comp, sm, nm))
    return actors, old_holders, level_mesh_names, import_paths, comp_entries


def main():
    if unreal is None:
        raise RuntimeError('Run place_trees.py inside Unreal Editor: Tools > Execute Python Script...')

    acts = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    actors, old_holders, level_mesh_names, import_paths, comp_entries = scan_open_level(acts)

    path = find_glb(level_mesh_names, import_paths)
    inst, nontree_bb, tree_bb, total_bb = read_glb_data(path)
    if not inst:
        raise RuntimeError(f'No EXT_mesh_gpu_instancing trees found in {path}')

    nontree_by_clean = {_clean(k): (k, v) for k, v in nontree_bb.items()}
    inst_keys = set(inst.keys())

    # Separate level components into tree components vs city (terrain/building) components
    tree_actors_only = {}
    actor_has_city_mesh = set()
    tree_comps_on_mixed_actors = []
    tree_meshes = {}
    city_packages = {}
    calib_pairs = []
    local_pairs = []
    ref_city_actor = None
    ref_city_comp = None
    ref_city_sm = None

    for a, comp, sm, nm in comp_entries:
        tname = nm if nm in inst_keys else canonical_tree_name(nm)
        if tname and tname in inst_keys:
            tree_meshes.setdefault(tname, sm)
            tree_actors_only.setdefault(a, []).append(comp)
            continue

        actor_has_city_mesh.add(a)
        pkg_folder = '/'.join(sm.get_path_name().split('.')[0].split('/')[:-1])
        if pkg_folder.startswith('/Game'):
            city_packages[pkg_folder] = city_packages.get(pkg_folder, 0) + 1

        if ref_city_actor is None or nm == 'ground_main' or _clean(nm) == 'ground_main':
            ref_city_actor, ref_city_comp, ref_city_sm = a, comp, sm

        if isinstance(comp, unreal.InstancedStaticMeshComponent):
            continue
        bb_g = nontree_bb.get(nm) or (nontree_by_clean[_clean(nm)][1] if _clean(nm) in nontree_by_clean else None)
        if bb_g:
            glo, ghi = bb_g
            gc = ((glo[0] + ghi[0]) * 0.5, (glo[1] + ghi[1]) * 0.5, (glo[2] + ghi[2]) * 0.5)
            ulo, uhi = sm_bbox_cm(sm)
            uc_local = ((ulo[0] + uhi[0]) * 0.5, (ulo[1] + uhi[1]) * 0.5, (ulo[2] + uhi[2]) * 0.5)
            fn = tf_point_fn(comp_world_tf(a, comp))
            uc_world = fn(uc_local)
            calib_pairs.append((gc, uc_world))
            local_pairs.append((gc, uc_local))

    actors_to_destroy = list(old_holders)
    for a, comps in tree_actors_only.items():
        if a in actor_has_city_mesh:
            tree_comps_on_mixed_actors.extend(comps)
        else:
            actors_to_destroy.append(a)

    # Find any missing tree StaticMeshes in AssetRegistry, preferring the same /Game folder as the open level's city meshes!
    preferred_pkg = max(city_packages, key=city_packages.get) if city_packages else ''
    missing = [k for k in inst if k not in tree_meshes]
    if missing:
        reg = unreal.AssetRegistryHelpers.get_asset_registry()
        candidates_by_key = {}
        for d in reg.get_assets_by_class(unreal.TopLevelAssetPath('/Script/Engine', 'StaticMesh')):
            pkg = str(d.package_path)
            if not pkg.startswith('/Game'):
                continue
            anm = str(d.asset_name)
            tname = anm if anm in inst_keys else canonical_tree_name(anm)
            if tname and tname in missing:
                rank = 2 if (preferred_pkg and pkg == preferred_pkg) else (1 if (preferred_pkg and pkg.startswith(preferred_pkg.rsplit('/', 1)[0])) else 0)
                prev = candidates_by_key.get(tname)
                if prev is None or rank > prev[0]:
                    candidates_by_key[tname] = (rank, d)
        for tname, (_, d) in candidates_by_key.items():
            tree_meshes[tname] = d.get_asset()

    missing = [k for k in inst if k not in tree_meshes]
    if missing:
        raise RuntimeError(f'Tree StaticMeshes not found in Unreal project (import {os.path.basename(path)} first): {missing}')

    # Determine local StaticMesh +X direction (sm_x0_angle) from unbaked local_pairs if available, else from world solver
    local_fit = solve_gltf_to_world(local_pairs) if len(local_pairs) >= 4 else None

    # Solve exact glTF -> Unreal World transform
    world_fit = solve_gltf_to_world(calib_pairs)
    calib_mode = f'{len(calib_pairs)} level meshes'
    if world_fit is None and ref_city_sm is not None and total_bb is not None:
        sm_bb = sm_bbox_cm(ref_city_sm)
        fn = tf_point_fn(comp_world_tf(ref_city_actor, ref_city_comp))
        world_fit = solve_from_single_bbox(total_bb, sm_bb, fn)
        calib_mode = f'combined bbox ({ref_city_sm.get_name()})'
    if world_fit is None:
        # Ultimate fallback if level has no city meshes at all yet
        base_tf = old_holders[0].get_actor_transform() if old_holders else unreal.Transform()
        fn = tf_point_fn(base_tf)
        p0 = fn((0.0, 0.0, 0.0))
        world_fit = (
            tuple(fn((100.0, 0.0, 0.0))[k] - p0[k] for k in range(3)),
            tuple(fn((0.0, 0.0, 100.0))[k] - p0[k] for k in range(3)),
            tuple(fn((0.0, 100.0, 0.0))[k] - p0[k] for k in range(3)),
            p0,
            0.0,
        )
        calib_mode = 'default (X, Z, Y) fallback'

    col_x, col_y, col_z, offset, med_err = world_fit
    if local_fit is not None:
        sm_x0_angle = math.atan2(local_fit[0][1], local_fit[0][0])
    else:
        # Infer local importer +X axis from world col_x stripped of actor yaw
        actor_yaw = math.radians(float(comp_world_tf(ref_city_actor, ref_city_comp).rotation.rotator().yaw)) if ref_city_actor else 0.0
        sm_x0_angle = math.atan2(col_x[1], col_x[0]) - actor_yaw

    parent_actor = ref_city_actor.get_attach_parent_actor() if (ref_city_actor and hasattr(ref_city_actor, 'get_attach_parent_actor')) else None

    with unreal.ScopedEditorTransaction('Place trees'):
        holder = acts.spawn_actor_from_class(unreal.Actor, unreal.Vector(0.0, 0.0, 0.0))
        holder.set_actor_label(LABEL)
        holder.set_editor_property('tags', ['district_trees'])
        total = 0
        trunks = []

        for name, L in inst.items():
            sm = tree_meshes[name]
            piv_shift, _ = tree_pivot_shift_cm(sm, tree_bb.get(name))
            c = add_component(holder, unreal.HierarchicalInstancedStaticMeshComponent, name)
            c.set_editor_property('static_mesh', sm)
            c.set_mobility(unreal.ComponentMobility.STATIC)
            c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            if CULL_M:
                c.set_cull_distances(0, int(CULL_M * 100))

            tr, up_pos, up_u, k_xy, k_z = build_instance_transforms(
                L, col_x, col_y, col_z, offset, sm_x0_angle=sm_x0_angle, piv_shift=piv_shift
            )
            c.add_instances(tr, False, False)
            total += len(tr)

            r = TRUNK.get(name.split('_')[1])
            if r:
                half_h = 150.0 * k_z
                ux, uy, uz = up_u[0] * half_h, up_u[1] * half_h, up_u[2] * half_h
                sc_cyl = unreal.Vector(r * 2.0 * k_xy, r * 2.0 * k_xy, 3.0 * k_z)
                for wx, wy, wz, rot in up_pos:
                    trunks.append(unreal.Transform(
                        location=unreal.Vector(wx + ux, wy + uy, wz + uz),
                        rotation=rot,
                        scale=sc_cyl,
                    ))

        if SOLID_TRUNKS and trunks:
            c = add_component(holder, unreal.InstancedStaticMeshComponent, 'trunk_collision')
            c.set_editor_property('static_mesh', unreal.load_asset('/Engine/BasicShapes/Cylinder'))
            c.set_mobility(unreal.ComponentMobility.STATIC)
            c.set_collision_profile_name('BlockAll')
            c.add_instances(trunks, False, False)
            c.set_visibility(False)
            c.set_editor_property('cast_shadow', False)

        # Attach under the imported city's Scene root actor (keeping exact calibrated world coords!) so moving the city later moves Trees too
        if parent_actor and parent_actor not in actors_to_destroy:
            try:
                rule = unreal.AttachmentRule.KEEP_WORLD
                holder.attach_to_actor(parent_actor, '', rule, rule, rule, False)
            except Exception:
                pass

        # Disable any tree components living on mixed city actors (without deleting the city actor!)
        for comp in tree_comps_on_mixed_actors:
            try:
                if isinstance(comp, unreal.InstancedStaticMeshComponent):
                    comp.clear_instances()
                comp.set_visibility(False, True)
                comp.set_hidden_in_game(True)
                comp.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            except Exception:
                pass

        for a in actors_to_destroy:
            try:
                acts.destroy_actor(a)
            except Exception:
                pass

    unreal.log(
        f'place_trees: placed {total} trees ({len(inst)} models, {len(trunks)} solid trunks) from {os.path.basename(path)} '
        f'[calibrated via {calib_mode}, median error {med_err:.2f} cm, '
        f'col_x=({col_x[0]:.1f},{col_x[1]:.1f},{col_x[2]:.1f}), col_z=({col_z[0]:.1f},{col_z[1]:.1f},{col_z[2]:.1f})]. '
        f'Save the level to keep them.'
    )
    return holder


if __name__ == '__main__':
    main()
