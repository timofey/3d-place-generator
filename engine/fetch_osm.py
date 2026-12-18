"""python engine/fetch_osm.py -d NAME [--force] -> data/osm_raw.json (ways, buildings, entrances) + data/osm_nodes.json (signals, stops, gates, ...).
Refuses to overwrite: styles, edge indices and landmarks are keyed to the downloaded outlines, so a refresh needs a check afterwards."""
import os, re, sys, time, requests
from district import DIR
from geo import AREA, to_ll
raw, pts = f'{DIR}/data/osm_raw.json', f'{DIR}/data/osm_nodes.json'
need = [p for p in (raw, pts) if '--force' in sys.argv or not os.path.exists(p)]          # a failed run continues with the missing file
if not need: sys.exit(f'{raw} exists; add --force to replace it')
x0, y0, x1, y1 = AREA.buffer(250).bounds; (a, b), (c, d) = to_ll(x0, y0), to_ll(x1, y1); box = f'{a:.5f},{b:.5f},{c:.5f},{d:.5f}'
Q1 = f'''[out:json][timeout:120];
(way({box});relation["building"]({box});relation["type"="multipolygon"]({box});node["entrance"]({box});node["shop"]({box});node["amenity"]({box}););
out body;>;out skel qt;'''
Q2 = f'''[out:json][timeout:90];
node({box})[~"^(historic|tourism|man_made|amenity|natural|highway|leisure|barrier|artwork_type|memorial|playground|emergency|public_transport|railway|power|advertising|shop|traffic_calming|traffic_sign|crossing)$"~"."];
out body;'''
HOSTS = ['https://overpass-api.de/api/interpreter', 'https://lz4.overpass-api.de/api/interpreter', 'https://overpass-api.de/api/interpreter', 'https://overpass.private.coffee/api/interpreter', 'https://overpass.kumi.systems/api/interpreter']
def get(q, path):
    err = None
    for k in range(8):                            # public servers are often busy: rotate and wait
        try:
            r = requests.post(HOSTS[k % len(HOSTS)], data=dict(data=q), headers={'User-Agent': 'osm-3d-model/0.1'}, timeout=180)
            if r.ok and r.text.lstrip().startswith('{') and r.json().get('elements'): open(path, 'wb').write(r.content); return len(r.json()['elements'])
            why = re.search(r'(?:Error</strong>|"remark")\s*:\s*"?([^<"]{1,120})', r.text); err = f'{r.status_code} {HOSTS[k % len(HOSTS)]} {why.group(1) if why else "no data in the answer"}'; print('  busy, trying again:', err, flush=True)
        except (requests.RequestException, ValueError) as e: err = repr(e)[:120]
        time.sleep(5+5*k)
    sys.exit(f'Overpass failed: {err}. Run the same command again in a few minutes; finished files are kept')
os.makedirs(f'{DIR}/data', exist_ok=True); open(f'{DIR}/data/overpass_query.txt', 'w').write(Q1+'\n'); open(f'{DIR}/data/overpass_nodes_query.txt', 'w').write(Q2+'\n')
print('bbox', box)
for q, p, n in ((Q1, raw, 'elements'), (Q2, pts, 'nodes')):
    if p in need: print(n, get(q, p), flush=True)
