"""For every large building pick Street View camera spots facing its two main sides.
Output: data/views.json  [{b,num,side,url,dist}]"""
import json, math, sys
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree
from geo import *
o = OSM(); B = o.buildings(); roads = o.roads()
tree = STRtree([b[2] for b in B]); views = []
MIN = float(sys.argv[1]) if len(sys.argv) > 1 else 400
cams = []
for _, _, l in roads:
    d = 0
    while d < l.length: p = l.interpolate(d); cams.append((p.x, p.y)); d += 8
for bid, t, p in sorted(B, key=lambda b: -b[2].area):
    if p.area < MIN: continue
    c = list(p.exterior.coords); ccw = p.exterior.is_ccw
    cand = []
    for a, b in zip(c, c[1:]):
        L = math.dist(a, b)
        if L < 9: continue
        m = ((a[0]+b[0])/2, (a[1]+b[1])/2); n = ((b[1]-a[1])/L, (a[0]-b[0])/L)
        if not ccw: n = (-n[0], -n[1])
        for q in cams:
            v = (q[0]-m[0], q[1]-m[1]); D = math.hypot(*v)
            if not 14 < D < 95: continue
            cos = (v[0]*n[0]+v[1]*n[1])/D
            if cos < .5: continue
            ray = LineString([(m[0]+n[0]*.5, m[1]+n[1]*.5), q])
            if any(B[i][2].intersects(ray) for i in tree.query(ray)): continue
            cand.append((cos*min(L, 60)/(1+abs(D-45)/45), n, m, q, D))
    cand.sort(key=lambda x: -x[0]); picked = []
    for s in cand:
        if all(s[1][0]*k[1][0]+s[1][1]*k[1][1] < .3 for k in picked): picked.append(s)
        if len(picked) == 2: break
    for s in picked:
        _, n, m, q, D = s; la, lo = to_ll(*q)
        h = math.degrees(math.atan2(m[0]-q[0], m[1]-q[1])) % 360
        fov = max(35, min(90, math.degrees(2*math.atan(38/D))))
        hgt = 3*int(float(t.get('building:levels', 2)))
        pitch = math.degrees(math.atan2(hgt/2-1.5, D))
        views.append(dict(b=bid, num=t.get('addr:housenumber', t.get('name', '?')), dist=round(D), xy=[round(v) for v in q],
            side='ENWS'[round(math.degrees(math.atan2(n[1], n[0]))/90) % 4],
            url=f'https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={la:.6f},{lo:.6f}&heading={h:.0f}&pitch={pitch:.0f}&fov={fov:.0f}'))
json.dump(views, open(f'{DIR}/data/views.json', 'w'), indent=1, ensure_ascii=False)
for i, v in enumerate(views): print(i, v['num'], v['b'], v['side'], v['dist'], v['url'].split('viewpoint=')[1])
