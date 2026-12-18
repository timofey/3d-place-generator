"""Independent scale check: WGS84 geodesic footprint edges + storeys vs the geometry actually stored in the GLB."""
import json, struct, numpy as np
from pyproj import Geod
from geo import *; from district import GLB; from stylebook import looks
b = open(GLB, 'rb').read(); n = struct.unpack('<I', b[12:16])[0]; J = json.loads(b[20:20+n]); G = Geod(ellps='WGS84'); o = OSM(); B = {i: (t, p) for i, t, p in o.buildings(60)}; APT, _, _ = looks(o)
A = [to_xy(*c) for c in CORNERS]; print('corner-to-corner  local m  vs  geodesic m')
for i in range(len(A)): (a, c), (d, e) = CORNERS[i], CORNERS[(i+1) % len(A)]; print(f'  {math.dist(A[i], A[(i+1)%len(A)]):8.2f} {G.inv(c, a, e, d)[2]:8.2f}')
bad = 0; ent = o.entrances(); tot = 0
for nd in J['nodes']:
    x = nd.get('extras')
    if not x or x['osm_id'] not in APT: continue
    ac = [J['accessors'][p['attributes']['POSITION']] for p in J['meshes'][nd['mesh']]['primitives']]; lo = np.min([a['min'] for a in ac], 0); hi = np.max([a['max'] for a in ac], 0); t, p = B[x['osm_id']]; q = p.bounds
    dx = max(abs(lo[0]-q[0]), abs(hi[0]-q[2]), abs(-hi[2]-q[1]), abs(-lo[2]-q[3])); ne = sum(p.exterior.distance(e) < .6 for e, _ in ent); tot += ne; ok = dx < 2.6 and x['storeys'] == int(float(t.get('building:levels', 9))) and ne == x['stairwells']; bad += not ok
    if not ok: print(f"  No.{x['number']}: overhang beyond footprint {dx:.2f} m, storeys {x['storeys']}, stairwells {x['stairwells']}/{ne}, total height {hi[1]-lo[1]:.1f} m", '<-- CHECK')
print(f'{len(APT)} apartment blocks, {tot} stairwells, {bad} problems'); raise SystemExit(bad > 0)
