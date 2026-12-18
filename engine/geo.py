"""OSM loading for the current district, plus small geometry helpers."""
import json, math, os, numpy as np, shapely
from shapely.geometry import Polygon, LineString, Point
from district import ROOT, DIR
from projection import ORIGIN, CORNERS, KX, KY, to_xy, to_ll
AREA = Polygon([to_xy(*c) for c in CORNERS])

class OSM:
    def __init__(self, path=f'{DIR}/data/osm_raw.json'):
        self.el = json.load(open(path))['elements']
        # Overpass emits nodes twice (tagged 'body' + untagged 'skel'): never let skel win.
        self.N = {}
        for e in self.el:
            if e['type'] == 'node' and (e['id'] not in self.N or 'tags' in e): self.N[e['id']] = e
        self.W = {e['id']: e for e in self.el if e['type'] == 'way'}
        self.R = {e['id']: e for e in self.el if e['type'] == 'relation'}
    def xy(self, nid): n = self.N[nid]; return to_xy(n['lat'], n['lon'])
    def pts(self, way): return [self.xy(n) for n in way['nodes'] if n in self.N]
    def buildings(self, margin=40):
        """[(id, tags, Polygon)] - ways plus multipolygon relations (with courtyards)."""
        A, out = AREA.buffer(margin), []
        for w in self.W.values():
            t = w.get('tags', {})
            if 'building' in t and len(w['nodes']) > 3:
                p = Polygon(self.pts(w)).buffer(0)
                if p.intersects(A): out.append((w['id'], t, p))
        for r in self.R.values():
            t = r.get('tags', {})
            if 'building' not in t: continue
            rings = {'outer': [], 'inner': []}
            for m in r['members']:
                if m['type'] == 'way' and m['ref'] in self.W:
                    rings.setdefault(m['role'] or 'outer', []).append(self.pts(self.W[m['ref']]))
            for o in rings['outer']:
                if len(o) < 4: continue
                p = Polygon(o, [i for i in rings['inner'] if len(i) > 3]).buffer(0)
                if p.intersects(A): out.append((r['id'], t, p))
        return out
    def entrances(self):
        return [(Point(self.xy(i)), n['tags']) for i, n in self.N.items() if 'entrance' in n.get('tags', {})]
    def roads(self, kinds=('primary','secondary','secondary_link','residential','service','unclassified','tertiary')):
        return [(w['id'], w['tags'], LineString(self.pts(w))) for w in self.W.values()
                if w.get('tags', {}).get('highway') in kinds and len(w['nodes']) > 1]

def cross2(a, b): return a[..., 0]*b[..., 1]-a[..., 1]*b[..., 0]   # numpy>=2.5 dropped 2-D np.cross

def ring(p, tol):
    """CCW vertex list without near-collinear points, starting at a real corner"""
    c = np.array(shapely.orient_polygons(p).exterior.coords)[:-1]; n = len(c)
    ang = [abs((math.atan2(*(c[(i+1) % n]-c[i])[::-1])-math.atan2(*(c[i]-c[i-1])[::-1])+math.pi) % (2*math.pi)-math.pi) for i in range(n)]
    c = np.roll(c, -int(np.argmax(ang)), 0); q = np.array(LineString(np.vstack([c, c[:1]])).simplify(tol).coords)[:-1]; return q if len(q) > 2 else c
