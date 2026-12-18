"""Find see-through holes the way a game engine shows them (back faces are invisible).
.venv/bin/python engine/check_holes.py -d NAME [name filter] [-v]   ->  holes per building and in the ground, worst spots with a ray to reproduce them
Walls: rays start 2.5 m outside each footprint edge, level, aimed straight in.  A hole = the ray first meets a back face and the first front face
behind it is more than 1.5 m inside the wall line (or there is none): you would see the inside of the building through a gap.  Rays that hit
nothing (above the roof) do not count, nor rays that start enclosed by the building's own geometry (inside a neighbouring wall's balcony at a
concave corner): looking out, they see a back face too.  Small buildings and the context are checked against every footprint not owned by a node.
Ground: rays straight down every metre over the ground nodes; a hole = nothing below, or a back face first.
The first half runs in the project venv (shapely: footprints); it then calls Blender, which runs the second half (BVH ray casts).
Run after changing a building template; 0 is the goal, a handful of single rays at sharp corners is noise."""
import sys, os, json, struct, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import district
OUT = f'{district.DIR}/out/holes_rings.json'
try: import bpy
except ImportError: bpy = None
if bpy is None:                                  # ---- venv: outlines for every building node, then hand over to Blender
    from geo import OSM, ring
    o = OSM(); B = {i: p for i, t, p in o.buildings(60) if p.geom_type == 'Polygon'}
    b = open(district.GLB, 'rb').read(); n = struct.unpack('<I', b[12:16])[0]; J = json.loads(b[20:20+n]); out = {}; own = set()
    for nd in J['nodes']:
        x = nd.get('extras', {}); i = x.get('osm_id')
        if i not in B or 'mesh' not in nd: continue
        ac = [J['accessors'][p['attributes']['POSITION']] for p in J['meshes'][nd['mesh']]['primitives']]; own.add(i)
        out[nd['name']] = [dict(ring=ring(B[i], .8 if x.get('stairwells') is not None else .25).tolist(), z0=min(a['min'][1] for a in ac), z1=max(a['max'][1] for a in ac))]
    for nm in ('small_buildings', 'context'): out[nm] = [dict(ring=ring(p, .15).tolist()) for i, p in B.items() if i not in own]
    from geo import AREA; out['_ground'] = list(AREA.buffer(42, join_style=2).exterior.coords)          # ground.EXT less 3 m
    json.dump(out, open(OUT, 'w'))
    r = subprocess.run(['blender', '-b', '-P', os.path.abspath(__file__), '--', '-d', district.NAME, *sys.argv[1:]], capture_output=True, text=True)
    print('\n'.join(l for l in r.stdout.splitlines() if l.startswith(('HOLES', '  '))) or r.stdout[-3000:]+r.stderr[-3000:]); sys.exit(r.returncode)
# ---- Blender
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
a = sys.argv[sys.argv.index('--')+1:]; V_ = '-v' in a; a = [x for x in a if x != '-v']; FILT = a[0] if a else ''
START, REACH, STEP_U, STEP_Z = 2.5, 40., .05, .1
b = open(district.GLB, 'rb').read(); n = struct.unpack('<I', b[12:16])[0]; J = json.loads(b[20:20+n]); o = 28+n
def A(i):
    q = J['accessors'][i]; v = J['bufferViews'][q['bufferView']]; k = {'SCALAR': 1, 'VEC3': 3}[q['type']]
    return np.frombuffer(b, {5126: 'f4', 5125: 'u4'}[q['componentType']], q['count']*k, o+v['byteOffset']).reshape(-1, k)
def mesh(nodes):
    V, T, DS = [], [], []; c = 0
    for nd in nodes:
        for p in J['meshes'][nd['mesh']]['primitives']:
            m = J['materials'][p['material']]
            if m.get('alphaMode') == 'BLEND': continue
            P = A(p['attributes']['POSITION']); t = A(p['indices']).reshape(-1, 3); V.append(np.column_stack([P[:, 0], -P[:, 2], P[:, 1]])); T.append(t+c); c += len(P); DS += [bool(m.get('doubleSided'))]*len(t)
    V = np.vstack(V); T = np.vstack(T); return V, BVHTree.FromPolygons([tuple(v) for v in V.tolist()], [tuple(t) for t in T.tolist()]), DS
def report(nm, cnt, L, what):
    sp = []                                      # spots = runs of neighbouring rays
    for key, u, z, ray in sorted(L, key=lambda r: r[:3]):
        s = next((s for s in sp if s['k'] == key and abs(s['u1']-u) < .26 and s['z0']-.31 < z < s['z1']+.31), None)
        if s: s['u1'] = max(s['u1'], u); s['z0'] = min(s['z0'], z); s['z1'] = max(s['z1'], z); s['n'] += 1
        else: sp.append(dict(k=key, u0=u, u1=u, z0=z, z1=z, n=1, ray=ray))
    sp.sort(key=lambda s: -s['n']); print(f'HOLES {nm}: {len(L)} of {cnt} rays, {len(sp)} spots')
    for s in sp[:12 if V_ else 3]: print(f"  {what} {s['k']} u {s['u0']:.2f}..{s['u1']:.2f} z {s['z0']:.1f}..{s['z1']:.1f}  {s['n']} rays; first ray from {s['ray']}")
rings = json.load(open(OUT)); tot = 0; bad = 0; nb = 0
for nd in J['nodes']:
    nm = nd['name']
    if nm not in rings or FILT not in nm or 'mesh' not in nd: continue
    V, bvh, DS = mesh([nd]); holes = []; cnt = 0
    for ri, R in enumerate(rings[nm]):
        rg = np.array(R['ring']); k = len(rg)
        if 'z0' not in R:                        # shared node: height range of its vertices around this footprint
            lo, hi = rg.min(0)-1, rg.max(0)+1; w = ((V[:, :2] > lo) & (V[:, :2] < hi)).all(1)
            if w.sum() < 8: continue
            R['z0'], R['z1'] = float(V[w, 2].min()), float(V[w, 2].max())
        nb += 1
        for i in range(k):
            p0, p1 = rg[i], rg[(i+1) % k]; d = p1-p0; L = np.hypot(*d)
            if L < .3: continue
            d /= L; nv = np.array([d[1], -d[0]]); dr = Vector((-nv[0], -nv[1], 0)); away = [Vector((*w, 0)) for w in (nv, d, -d)]
            for u in np.arange(.025, L, STEP_U):
                q = p0+d*u+nv*START
                for z in np.arange(R['z0']+.05, R['z1'], STEP_Z):
                    s = Vector((q[0], q[1], z)); h, nn, idx, dist = bvh.ray_cast(s, dr, REACH); cnt += 1
                    if h is None or nn.dot(dr) < 0 or DS[idx]: continue
                    tr = dist                    # back faces are invisible: look for the first front face behind them
                    while True:
                        h, nn, idx, dist = bvh.ray_cast(h+dr*1e-4, dr, REACH-tr)
                        if h is None: tr = REACH; break
                        tr += dist+1e-4
                        if nn.dot(dr) < 0 or DS[idx]: break
                    if tr < START+1.5: continue  # e.g. a window reveal poking out at a sharp corner, with the wall right behind it
                    if any((lambda r: r[0] is not None and r[1].dot(w) > 0 and not DS[r[2]])(bvh.ray_cast(s, w, 30)) for w in away): continue   # start is enclosed (e.g. inside a neighbouring balcony): skip
                    holes.append(((ri, i) if len(rings[nm]) > 1 else i, round(float(u), 3), round(float(z), 2), f'{q[0]:.2f} {q[1]:.2f} {z:.2f} {-nv[0]:.4f} {-nv[1]:.4f}'))
    tot += len(holes); bad += bool(holes)
    if holes: report(nm, cnt, holes, 'edge' if len(rings[nm]) == 1 else '(footprint, edge)')
if 'ground' in FILT or not FILT:
    G = [nd for nd in J['nodes'] if nd['name'].startswith(('ground', 'bridge')) and 'mesh' in nd]; V, bvh, DS = mesh(G); lo, hi = V[:, :2].min(0)+3, V[:, :2].max(0)-3; holes = []; cnt = 0
    top = float(V[:, 2].max())+5; dn = Vector((0, 0, -1)); E = np.array(rings['_ground'])
    def inside(x, y): return sum(((a[1] > y) != (c[1] > y)) and x < a[0]+(y-a[1])*(c[0]-a[0])/(c[1]-a[1]) for a, c in zip(E, E[1:])) % 2 == 1
    for x in np.arange(lo[0], hi[0], 1.):
        for y in np.arange(lo[1], hi[1], 1.):
            if not inside(x, y): continue
            h, nn, idx, dist = bvh.ray_cast(Vector((x, y, top)), dn, 1000); cnt += 1
            if h is None or (nn.z < 0 and not DS[idx]): holes.append((x, y, 'nothing' if h is None else 'back face'))
    tot += len(holes); bad += bool(holes)
    if holes:
        cl = {}
        for x, y, why in holes: cl.setdefault((int(x//10)*10, int(y//10)*10), []).append((x, y, why))
        print(f'HOLES ground: {len(holes)} of {cnt} rays, {len(cl)} 10 m cells')
        for (cx, cy), L in sorted(cl.items(), key=lambda q: -len(q[1]))[:12 if V_ else 3]: print(f'  cell x {cx}..{cx+10} y {cy}..{cy+10}: {len(L)} rays, e.g. ({L[0][0]:.1f}, {L[0][1]:.1f}) {L[0][2]}')
print(f'HOLES total {tot}: {bad} problem nodes; {nb} footprints checked')
