"""python engine/animate.py -d NAME orbit|PATH [--name N] [--seconds 6] [--fps 12] [--res 640x360] [--samples 24] [--exposure .5] [--colors 160]
Renders a short camera move and packs it into districts/<name>/out/anim/<N>.gif (needs Blender and ffmpeg).
orbit = one loop round the district, or round a spot: "orbit:x,y,radius,height,look_height".
PATH  = key cameras "x,y,height,heading,pitch,fov; x,y,height,heading,pitch,fov; ..." in local metres, height above the ground."""
import glob, math, os, shutil, subprocess, sys, tempfile
import numpy as np
from scipy.interpolate import PchipInterpolator
import district; from district import DIR, NAME, ROOT
from projection import CORNERS, to_xy
a = sys.argv[1:]
def opt(n, d):
    if n in a: i = a.index(n); v = a[i+1]; del a[i:i+2]; return v
    return d
name, sec, fps, res = opt('--name', None), float(opt('--seconds', 6)), int(opt('--fps', 12)), opt('--res', '640x360')
samples, expo, colors = opt('--samples', '24'), opt('--exposure', '.5'), opt('--colors', '160')
if len(a) != 1: sys.exit(__doc__)
n = round(sec*fps)
if a[0].startswith('orbit'):
    if ':' in a[0]: cx, cy, r, h, lh = map(float, a[0].split(':')[1].split(','))
    else: P = np.array([to_xy(*c) for c in CORNERS]); cx, cy = P.mean(0); r = float(np.hypot(*(P-[cx, cy]).T).max())*1.15; h, lh = r*.6, 0
    K = []
    for k in range(n): t = 2*math.pi*k/n; K.append((cx-r*math.sin(t), cy-r*math.cos(t), h, math.degrees(t) % 360, -math.degrees(math.atan2(h-lh, r)), 46))
    name = name or 'orbit'
else:
    Q = np.array([[float(v) for v in q.split(',')] for q in a[0].split(';')]); Q[:, 3] = np.degrees(np.unwrap(np.radians(Q[:, 3])))
    s = np.r_[0, np.cumsum(np.maximum(np.hypot(*np.diff(Q[:, :2], axis=0).T), 1))]; K = PchipInterpolator(s/s[-1], Q)(np.linspace(0, 1, n)); name = name or 'path'
out = f'{DIR}/out/anim'; os.makedirs(out, exist_ok=True); tmp = tempfile.mkdtemp(prefix='frames_', dir=out)
try:
    v = ['xyr:'+','.join(f'{q:.3f}' for q in k)+f',{i:04d}' for i, k in enumerate(K)]
    subprocess.run(['blender', '-b', '-P', f'{ROOT}/engine/render.py', '--', '-d', NAME, '--samples', samples, '--res', res, '--exposure', expo, '--out', tmp, *v], check=True, stdout=subprocess.DEVNULL)
    if len(glob.glob(f'{tmp}/*.jpg')) != n: sys.exit('Blender did not render every frame')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', str(fps), '-i', f'{tmp}/%04d.jpg', '-vf', f'split[a][b];[a]palettegen=max_colors={colors}:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle', '-loop', '0', f'{out}/{name}.gif'], check=True)
finally: shutil.rmtree(tmp)
gif = f'{out}/{name}.gif'; print(f'{gif} {os.path.getsize(gif)/1e6:.1f} MB, {n} frames')
