"""python engine/compare.py 4 5 6 ... -> renders the same camera as each Street View reference and writes out/compare/<n>.jpg (photo left, model right)"""
import json, subprocess, sys, os
from PIL import Image
from geo import ROOT, DIR
idx = json.load(open(f'{DIR}/refs/index.json')); ns = sys.argv[1:] or list(idx); o = f'{DIR}/out/compare'; os.makedirs(o, exist_ok=True)
size = {n: Image.open(f'{DIR}/refs/{idx[n]["file"]}').size for n in ns}
for wh in set(size.values()):                     # one Blender run per image size
    g = [n for n in ns if size[n] == wh]; W, Hh = 915, round(915*wh[1]/wh[0]); W, Hh = (W, Hh) if Hh <= 915 else (round(915*wh[0]/wh[1]), 915)
    v = [('xyz:'+','.join(map(str, idx[n]['cam'])) if 'cam' in idx[n] else 'xyr:'+','.join(map(str, idx[n]['camr'])) if 'camr' in idx[n] else 'sv:'+','.join(map(str, idx[n]['pose'])))+f',r_{n}' for n in g]
    r = subprocess.run(['blender', '-b', '-P', f'{ROOT}/engine/render.py', '--', '--samples', '24', '--res', f'{W}x{Hh}', '--out', o, *v], capture_output=True, text=True)
    if r.stdout.count('RENDERED') != len(g): print(r.stdout[-2000:], r.stderr[-2000:]); sys.exit(1)
    for n in g:
        a = Image.open(f'{DIR}/refs/{idx[n]["file"]}').convert('RGB').resize((W, Hh)); b = Image.open(f'{o}/r_{n}.jpg'); c = Image.new('RGB', (2*W, Hh)); c.paste(a, (0, 0)); c.paste(b, (W, 0)); c.save(f'{o}/{n}.jpg', quality=88); os.remove(f'{o}/r_{n}.jpg')
