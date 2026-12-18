"""references.py of the district -> refs/index.json (photo <-> camera pose), used by compare.py."""
import glob, json, os, re
import district; from district import DIR
REF = district.part('references'); d = f'{DIR}/refs/streetview'; out = {}; os.makedirs(d, exist_ok=True)
for f in glob.glob(f'{d}/screenshot-*-*.jpg'): k = int(re.findall(r'-(\d+)\.jpg', f)[0]); os.rename(f, f'{d}/{k:03d}.jpg')      # browser screenshots -> NNN.jpg
for l in getattr(REF, 'RAW', '').splitlines():
    if not l.strip(): continue
    n, pose, name = l.split(); out[n] = dict(file=f'streetview/{int(n):03d}.jpg', pose=[float(v) for v in pose.split(',')], name=name)
for n, f, d_ in getattr(REF, 'EXTRA', []): out[n] = dict(file=f, name=n, **d_)
json.dump(out, open(f'{DIR}/refs/index.json', 'w'), indent=0); print(len(out))
