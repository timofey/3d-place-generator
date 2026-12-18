"""Procedural PBR textures. Wall albedos are near-white: the per-building colour is the material factor.
Writes textures/<name>.jpg, <name>_n.jpg (normal), <name>_mr.jpg (G=roughness,B=metallic)."""
import numpy as np, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from scipy.ndimage import gaussian_filter as gf
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = f'{ROOT}/engine/textures'; os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(7)

def noise(n, s, m=None):
    """unit-variance tileable gaussian noise at pixel scale s"""
    a = gf(rng.standard_normal((n, m or n)), s, mode='wrap'); return (a-a.mean())/a.std()
def fbm(n, scales, w=None):
    w = w or [1]*len(scales); a = sum(k*noise(n, s) for k, s in zip(w, scales)); return a/a.std()
def save(name, rgb, height=None, strength=2.0, rough=None, q=90):
    rgb = np.asarray(rgb, float)
    if rgb.ndim == 2: rgb = np.repeat(rgb[..., None], 3, 2)
    Image.fromarray((rgb.clip(0, 1)*255).astype('u1')).save(f'{OUT}/{name}.jpg', quality=q)
    if height is not None:
        gx = (np.roll(height, -1, 1)-np.roll(height, 1, 1))*strength; gy = (np.roll(height, -1, 0)-np.roll(height, 1, 0))*strength
        n = np.dstack([-gx, gy, np.ones_like(gx)]); n /= np.linalg.norm(n, axis=2, keepdims=True)
        Image.fromarray(((n*.5+.5)*255).astype('u1')).save(f'{OUT}/{name}_n.jpg', quality=q)
    if rough is not None:
        r = np.dstack([np.zeros_like(rough), rough.clip(0, 1), np.zeros_like(rough)])
        Image.fromarray((r*255).astype('u1')).save(f'{OUT}/{name}_mr.jpg', quality=q)

# ---------- facade panels: 2x2 atlas of variants, one cell = one concrete panel ----------
C = 1024
Y, X = np.mgrid[0:C, 0:C]
def edge_dist(): return np.minimum(np.minimum(X, C-1-X), np.minimum(Y, C-1-Y)).astype(float)
def streaks(n=C):
    """vertical rain streaks, stronger near the top"""
    a = gf(rng.standard_normal((n, n)), (90, 2.5), mode='wrap'); a = (a/a.std()).clip(.6, 3)-.6
    return a*np.linspace(1, .25, n)[:, None]
def panel(kind, seam):
    h = np.zeros((C, C)); v = np.ones((C, C))
    if kind == 'tile':                       # 5 cm ceramic mosaic
        p = 16; g = ((X % p) < 2) | ((Y % p) < 2); t = rng.normal(0, .028, (C//p, C//p))
        v = .93+np.kron(t, np.ones((p, p))); v[g] = .80; h = np.where(g, 0, 1.)
        lost = np.kron((fbm(64, [3, 8]) > 2.5), np.ones((p, p))); v = np.where(lost > 0, .70, v); h = np.where(lost > 0, 0, h)
    elif kind == 'plain':                    # fine pebble-dash / painted concrete
        g = noise(C, 1.2); v = .90+.035*g; h = g*.35
    elif kind == 'relief':                   # cast ornament: circles + diamonds (stair bays)
        p = 128; u = ((X % p)/p-.5); w = ((Y % p)/p-.5); r = np.hypot(u, w); d = abs(u)+abs(w)
        h = np.exp(-((r-.33)/.035)**2)+np.exp(-((d-.5)/.03)**2)+.8*np.exp(-((d-.17)/.03)**2)
        v = .80+.13*h.clip(0, 1)+.02*noise(C, 1)
    v = v+.022*fbm(C, [60, 160])-.035*streaks()
    e = edge_dist()+5*noise(C, 7)
    dirt = np.exp(-e/38.); v = v*(1-.10*dirt)
    rgb = np.dstack([v, v*.995, v*.985])
    s = 11 if seam == 'light' else 9
    m = np.clip((s+2-e)/4, 0, 1)[..., None]
    col = np.array([1.12, 1.11, 1.08]) if seam == 'light' else np.array([.30, .29, .28])
    patch = (fbm(C, [50]) > (.2 if seam == 'dark' else 9))[..., None]  # dark mastic only in places
    if seam == 'dark': col = np.where(patch, col, .62)
    rgb = rgb*(1-m)+col*m
    if seam == 'dark':                       # smeared sealant repairs
        sm = np.clip((20-e)/6, 0, 1)*(fbm(C, [35]) > 1.2); rgb = rgb*(1-.45*sm[..., None])
    h = h*(1-m[..., 0])-1.2*m[..., 0]*(seam == 'dark')
    return rgb, h
for kind in ('tile', 'plain', 'relief'):
    for seam in ('dark', 'light'):
        if kind == 'relief' and seam == 'dark': continue
        cells = [panel(kind, seam) for _ in range(4)]
        rgb = np.vstack([np.hstack([cells[0][0], cells[1][0]]), np.hstack([cells[2][0], cells[3][0]])])
        h = np.vstack([np.hstack([cells[0][1], cells[1][1]]), np.hstack([cells[2][1], cells[3][1]])])
        save(f'panel_{kind}_{seam}', rgb, h, dict(tile=.5, plain=.35, relief=2.2)[kind], q=86)

# ---------- tileable surfaces ----------
def tile(name, n, base, amp, scales, rough=None, strength=1., extra=None, w=None):
    f = fbm(n, scales, w); rgb = np.array(base)[None, None]*(1+amp*f[..., None]); h = f
    if extra: rgb, h = extra(rgb, h)
    save(name, rgb, h, strength); return rgb
def asphalt(cracks, light):
    def ex(rgb, h):
        n = len(h); g = noise(n, .8); rgb = rgb*(1+.10*g[..., None])
        if cracks:
            a = abs(fbm(n, [26, 60])); c = np.clip(1-a/.018, 0, 1)*(fbm(n, [120]) > .35); rgb = rgb*(1-.55*c[..., None]); h = h-3*c
            p = np.clip((fbm(n, [70, 140])-1.35)*6, 0, 1); rgb = rgb*(1-.07*p[..., None])
        return rgb*light, h*.2+g*.4
    return ex
tile('asphalt', 2048, [.37, .365, .355], .035, [8, 60, 200], extra=asphalt(True, 1), strength=.25)
tile('asphalt_yard', 2048, [.44, .43, .41], .06, [8, 60, 200], extra=asphalt(True, 1), strength=.35)
def slabs(rgb, h):
    n = len(h); y, x = np.mgrid[0:n, 0:n]; pw, ph = 128, 64; row = y//ph; xs = x+(row % 2)*64
    t = rng.normal(0, .05, (n//ph, n//pw+1)); t[:, -1] = t[:, 0]; v = t[row, (xs//pw) % (n//pw)]
    g = (xs % pw < 3) | (y % ph < 3); rgb = rgb*(1+v[..., None]); rgb[g] *= .62; return rgb, np.where(g, 0, 1.)+.1*noise(n, 1)
tile('paving', 1024, [.56, .50, .46], .04, [3, 50], extra=slabs, strength=.9)
tile('concrete', 1024, [.80, .79, .77], .045, [1, 12, 90], strength=.25)
tile('plinth', 1024, [.90, .89, .88], .05, [1.5, 20, 110], strength=.4)
tile('pebble', 1024, [.82, .81, .78], .075, [1.6, 3, 80], strength=.9)
tile('paint', 512, [.93, .93, .93], .012, [2, 60], strength=.08)
def bitumen(rgb, h):
    n = len(h); y = np.arange(n)[:, None]; g = (y % 256 < 5)*np.ones((1, n)); rgb = rgb*(1-.35*g[..., None])
    rgb = rgb*(1+.12*np.kron(rng.normal(0, 1, (n//256, 1)), np.ones((256, n))))[..., None] if False else rgb
    p = np.clip((fbm(n, [60, 120])-1.1)*4, 0, 1)[..., None]; return rgb*(1-.25*p), h*.3+g*1.5
tile('bitumen', 1024, [.40, .40, .40], .06, [1, 30, 120], extra=bitumen, strength=.5)
def grass(rgb, h):
    n = len(h); dry = np.clip(fbm(n, [18, 70])*.5+.35, 0, 1)[..., None]; fine = noise(n, (2.2, .8))+noise(n, (.8, 2.2))
    g = np.array([.31, .33, .18])*(1-dry)+np.array([.45, .40, .28])*dry
    return g*(1+.16*fine[..., None]+.05*h[..., None]), fine
tile('grass', 2048, [1, 1, 1], .0, [4, 30], extra=grass, strength=.35)
tile('soil', 1024, [.50, .43, .34], .07, [1.2, 10, 70], strength=.7)
tile('gravel_red', 1024, [.50, .27, .22], .05, [1, 8, 80], strength=.4)
def brick(rgb, h):
    n = len(h); y, x = np.mgrid[0:n, 0:n]; bh, bw = 32, 128; row = y//bh; xs = x+(row % 2)*64
    v = rng.normal(0, .09, (n//bh, n//bw))[row, (xs//bw) % (n//bw)]; g = (y % bh < 4) | (xs % bw < 4)
    rgb = rgb*(1+v[..., None]); rgb[g] = [.98, .97, .94]; rgb[g] *= .82; return rgb, np.where(g, 0, 1.)+.1*noise(n, 1.5)
tile('brick', 1024, [.82, .80, .78], .04, [1.5, 60], extra=brick, strength=1.2)
def corr(rgb, h):
    n = len(h); x = np.arange(n); s = np.sin(x/n*2*np.pi*16)[None]*np.ones((n, 1)); return rgb*(1+.10*s[..., None]), s*6
tile('corrugated', 512, [.88, .88, .88], .02, [2, 60], extra=corr, strength=.12)

# ---------- glazing atlases ----------
def glass(w, h, curtain=None):
    """interior + sky gradient seen through a pane"""
    y = np.linspace(0, 1, h)[:, None, None]; b = np.array([.13, .16, .19])+np.array([.20, .24, .28])*(1-y)*rng.uniform(.3, 1)
    im = np.repeat(b, w, 1)+.012*gf(rng.standard_normal((h, w, 1)), (9, 9, 0))
    k = rng.random() if curtain is None else curtain
    if k < .55:                               # tulle / curtains
        x = np.arange(w); f = .5+.5*np.sin(x/w*2*np.pi*rng.uniform(5, 11)+rng.uniform(0, 6)); c = np.array(
            [[.74, .75, .74], [.70, .66, .58], [.55, .58, .62], [.62, .48, .42], [.66, .70, .60]][rng.integers(5)])*rng.uniform(.55, .9)
        cov = np.ones(w, bool)
        if k < .3: m = rng.uniform(.18, .38); cov = (x < w*m) | (x > w*(1-m))
        a = (.55+.3*f)[None, :, None]*cov[None, :, None]; im = im*(1-a)+c*(.75+.25*f[None, :, None])*a
    return im
def window(W, H, sashes, frame, fw=None, sky=.25, transom=False, curtain=None):
    """sashes: relative widths. Returns rgb, roughness"""
    fw = fw or max(5, int(H*.045)); im = np.ones((H, W, 3))*np.array(frame); ro = np.full((H, W), .55)
    xs = np.cumsum([0]+list(sashes))/sum(sashes)*(W-fw); gl = glass(W, H, curtain)
    for i in range(len(sashes)):
        a, b = int(xs[i])+fw, int(xs[i+1]); y0 = fw
        if transom and i == transom-1: y0 = int(H*.30)+fw; s = slice(fw, int(H*.30)); im[s, a:b] = gl[s, a:b]*1.1; ro[s, a:b] = .07
        k = rng.uniform(.85, 1.15); im[y0:H-fw, a:b] = gl[y0:H-fw, a:b]*k; ro[y0:H-fw, a:b] = .07
        for t in range(3): im[y0+t, a:b] *= .6; im[y0:H-fw, a+t:a+t+1] *= .7   # gasket shadow
    return im, ro
def atlas(name, nx, ny, cw, ch, fn):
    A = np.zeros((ny*ch, nx*cw, 3)); R = np.zeros((ny*ch, nx*cw))
    for j in range(ny):
        for i in range(nx):
            a, r = fn(j*nx+i, cw, ch); A[j*ch:(j+1)*ch, i*cw:(i+1)*cw] = a; R[j*ch:(j+1)*ch, i*cw:(i+1)*cw] = r
    save(name, A, None, rough=R)
PVC, OLD, BROWN, GREEN = [.93, .93, .92], [.74, .71, .64], [.40, .27, .18], [.33, .42, .36]
def fr(p=(.74, .16, .10)): return [PVC, OLD, BROWN][rng.choice(3, p=p)]
atlas('win2', 4, 4, 384, 384, lambda k, w, h: window(w, h, [1, 1] if k % 3 else [1, .62], fr(), transom=(2 if k % 5 == 0 else 0)))
atlas('win3', 4, 4, 512, 384, lambda k, w, h: window(w, h, [[1, 1, 1], [1.2, .9, 1.2], [1, 1.5]][k % 3], fr()))
atlas('winstair', 2, 4, 768, 256, lambda k, w, h: window(w, h, [1, 1, 1, 1] if k % 2 else [1.3, 1, 1.3], fr((.6, .3, .1)), curtain=.9))
def loggia(k, w, h):
    f = [PVC, PVC, PVC, OLD, PVC, BROWN, [.55, .56, .55], PVC, GREEN, PVC, OLD, PVC, PVC, [.62, .50, .36], PVC, [.50, .50, .49]][k]
    a, r = window(w, h, [1]*[4, 5, 3, 6, 4, 5, 8, 4, 6, 3, 5, 4, 6, 7, 5, 8][k], f, fw=13 if f is PVC else 9, curtain=rng.choice([.1, .9, .9]))
    if k in (2, 9): j = slice(0, int(w*.22)); a[:, j] = np.array(PVC)*.97; r[:, j] = .5   # solid sandwich infill
    return a, r
atlas('loggia', 4, 4, 512, 256, loggia)
def curtainwall(k, w, h):
    a, r = window(w, h, [1, 1, 1, 1], [.55, .60, .63], fw=7, curtain=.9); a = a*np.array([.85, 1.12, 1.2]); a[h//2-4:h//2+3] = [.50, .56, .6]; return a, r
atlas('curtainwall', 2, 2, 512, 512, curtainwall)
def shop(k, w, h):
    a, r = window(w, h, [1, 1, 1], [[.90, .90, .89], [.30, .31, .33]][k % 2], fw=10, curtain=.9)
    y0 = int(h*.35); n = 26
    for _ in range(n):                        # goods / posters behind the glass
        x, y = rng.integers(14, w-70), rng.integers(y0, h-50); s = rng.integers(14, 60, 2); c = rng.uniform(.25, .6)+rng.normal(0, .09, 3)
        m = r[y:y+s[0], x:x+s[1]] < .1; a[y:y+s[0], x:x+s[1]][m] = a[y:y+s[0], x:x+s[1]][m]*.45+c*.55
    a[:y0][r[:y0] < .1] += .10; return a, r
atlas('shopfront', 4, 2, 512, 512, shop)

# ---------- doors, AC ----------
d = np.ones((512, 256, 3))*[.42, .43, .44]; d[:8] = d[:, :8] = d[:, -8:] = .25; d[250:300, 205:222] = [.75, .75, .72]; d[90:190, 60:150] = [.86, .86, .82]
for i in range(6): d[100+i*14:104+i*14, 68:140] = .45
save('door', d+.01*noise(512, 1, 256)[..., None])
a = np.ones((256, 384, 3))*.88; y, x = np.mgrid[0:256, 0:384]; r = np.hypot(x-140, y-128)
a[(r < 105)] = .30; a[(r < 105) & ((r % 14) < 4)] = .74; a[(r > 105) & (r < 111)] = .6; save('ac', a)

print(len(os.listdir(OUT)), 'files')
# painted kerb: 1.5 m white / 1.5 m dark blocks, u = metres/3
k = np.ones((64, 512, 3))*.80; k[:, 256:] = .16; k[:, ::85] *= .5; save('curb', k*(1+.10*fbm(512, [2, 12])[:64, :, None]))
# ---------- park / street furniture ----------
def leaf(rgb, h):
    n = len(h); a = noise(n, 2.2)+.8*noise(n, 5); b = np.clip(a*.5+.5, 0, 1)[..., None]; return np.array([.10, .16, .06])*(1-b)+np.array([.30, .42, .17])*b, a
tile('hedge', 1024, [1, 1, 1], 0, [4, 30], extra=leaf, strength=1.4)
def paver(rgb, h): return slabs(rgb, h)
tile('paver', 1024, [.86, .85, .83], .04, [3, 50], extra=paver, strength=.9)
def rubble(rgb, h):
    from scipy.spatial import cKDTree
    n = len(h); p = rng.random((260, 2))*n; q = np.vstack([p+[i*n, j*n] for i in (-1, 0, 1) for j in (-1, 0, 1)]); y, x = np.mgrid[0:n, 0:n]; d, i = cKDTree(q).query(np.dstack([y, x]).reshape(-1, 2), k=2)
    e = (d[:, 1]-d[:, 0]).reshape(n, n); t = rng.uniform(.72, 1, 260)[i[:, 0] % 260].reshape(n, n); j = np.clip(e/7, 0, 1); return rgb*(t*j+.45*(1-j))[..., None], j*3
tile('rubble', 1024, [.80, .77, .71], .03, [2, 40], extra=rubble, strength=.5)
w = sum(noise(512, s)*s for s in (6, 14, 30)); save('water', np.ones((512, 512, 3))*[.86, .95, .93]*(1+.03*noise(512, 20)[..., None]), w, .05)
def rgba(name, rgb, a): Image.fromarray((np.dstack([np.broadcast_to(rgb, a.shape+(3,)), a]).clip(0, 1)*255).astype('u1')).save(f'{OUT}/{name}.png')
y, x = np.mgrid[0:256, 0:256]; a = np.clip(gf(rng.standard_normal((256, 256)), (22, 1.6), mode='wrap')*9+.55, 0, 1); rgba('spray', np.array([.93, .97, 1.]), a*.75)
bars = ((x % 32) < 7) | ((y > 18) & (y < 34)) | ((y > 214) & (y < 230)); rgba('bars', np.array([1., 1., 1.]), bars.astype(float))                    # 1 tile = 1 m wide, full height
mesh = ((x % 32) < 5) | ((y % 32) < 5); rgba('mesh', np.array([1., 1., 1.]), mesh.astype(float))
# ---------- foliage cards (alpha) and bark ----------
def foliage(name, twigs, kind, base, seed, size=1.):
    """spray of twigs radiating from the centre with leaves along them: ragged outline, visible gaps"""
    R = np.random.default_rng(seed); im = Image.new('RGBA', (1024, 1024), (*[int(255*c) for c in base], 0)); d = ImageDraw.Draw(im)
    def col(y): v = R.uniform(.62, 1.3)*(1.12-.3*(y/1024)); return tuple(int(np.clip(255*b*v*R.uniform(.9, 1.1), 0, 255)) for b in base)+(255,)
    for k in range(twigs):
        t = k/twigs*6.283+R.normal(0, .18); p = np.array([512., 512.]); bend = R.normal(0, .035); L = R.uniform(300, 480)
        for q in np.arange(0, L, 17):
            t += bend; n = p+17*np.array([np.cos(t), np.sin(t)]); d.line([tuple(p), tuple(n)], fill=tuple(int(255*c*.55) for c in base)+(255,), width=6 if q < L/2 else 4); p = n
            for sd in (-1, 1):
                if kind == 'leaf':
                    e = t+sd*R.uniform(.5, 1.3); l, w = size*R.uniform(26, 42), size*R.uniform(10, 17); c = p+np.array([np.cos(e), np.sin(e)])*(l+3)
                    d.polygon([(c[0]+np.cos(e)*l*u-np.sin(e)*w*v, c[1]+np.sin(e)*l*u+np.cos(e)*w*v) for u, v in ((-1, 0), (-.4, .9), (.3, .7), (1, 0), (.3, -.7), (-.4, -.9))], fill=col(p[1]))
                else: e = t+sd*R.uniform(.45, .8); l = R.uniform(38, 62); d.line([tuple(p), (p[0]+np.cos(e)*l, p[1]+np.sin(e)*l)], fill=col(p[1]), width=9)
    im.save(f'{OUT}/{name}.png')
from math import sqrt as math_sqrt
foliage('leaf_poplar', 13, 'leaf', (.41, .48, .25), 1, 1.0); foliage('leaf_broad', 12, 'leaf', (.36, .45, .23), 2, 1.25); foliage('leaf_birch', 13, 'leaf', (.49, .55, .30), 3, .85); foliage('leaf_conifer', 17, 'needle', (.22, .32, .25), 4)
def bark(rgb, h): n = len(h); s = gf(rng.standard_normal((n, n)), (14, 2), mode='wrap'); s /= s.std(); return rgb*(1+.16*s[..., None]), s
tile('bark', 512, [.40, .35, .29], .05, [3, 30], extra=bark, strength=.8)
def bbark(rgb, h): n = len(h); s = gf(rng.standard_normal((n, n)), (2, 12), mode='wrap'); s /= s.std(); return rgb*(1-.75*np.clip(s-1.15, 0, 1)*1.0)[..., None], s
tile('bark_birch', 512, [.84, .83, .79], .03, [3, 30], extra=bbark, strength=.4)
# ---------- schools ----------
atlas('wingrid', 4, 2, 384, 512, lambda k, w, h: (lambda a, r: ([a.__setitem__((slice(int(h*q)-4, int(h*q)+4)), PVC) for q in (.27, .52, .77)], (a, r))[1])(*window(w, h, [1, 1, 1], PVC, fw=12, curtain=.9)))
atlas('win4w', 4, 2, 640, 384, lambda k, w, h: window(w, h, [1, 1, 1, 1], PVC, transom=0, curtain=[.1, .9, .4, .9, .2, .9, .45, .9][k]))          # school windows: white frames only
y, x = np.mgrid[0:256, 0:256]; g = ((x % 64) < 5) | ((y % 128) < 5); rgba('poly', np.array([.86, .92, .95]), np.where(g, 1., .34))          # polycarbonate sheet with ribs
# ---------- suburban houses ----------
def _noise(rng, n, s, m=None):
    a = gf(rng.standard_normal((n, m or n)), s, mode='wrap'); return (a-a.mean())/max(a.std(), 1e-6)
def suburban():
    """lap siding, roof shingles, ledgestone, sectional garage door, sash windows (templates/suburban.py)"""
    rng = np.random.default_rng(20175)

    # 1. Horizontal lap vinyl / Hardie plank siding (near-white albedo so material colour tints cleanly)
    N = 512
    y, x = np.mgrid[0:N, 0:N]
    course = 32  # 16 courses per tile
    pos = (y % course) / course
    # Slight lap bevel: shadow right under each overlap lip, subtle woodgrain noise
    grain = _noise(rng, N, (1.5, 18)) * 0.015 + _noise(rng, N, 24) * 0.012
    lip = np.where(pos < 0.12, 0.78 + 1.8 * pos, 0.94 - 0.05 * pos)
    h_sid = (1.0 - pos) * 0.8 + np.where(pos < 0.09, -0.5, 0.0) + grain * 2.0
    rgb_sid = np.clip(lip + grain, 0.65, 1.0)
    save('siding', rgb_sid, h_sid, strength=2.4)

    # 2. Architectural asphalt roof shingles (staggered tabs + granule texture)
    row_h, tab_w = 32, 64
    row = y // row_h
    stag = (row * 27 + (rng.integers(0, 16, N // row_h)[row])) % tab_w
    xs = (x + stag) % N
    in_row = (y % row_h) / row_h
    gap_x = (xs % tab_w) < 3
    gap_y = (y % row_h) < 3
    tab_var = rng.normal(0, 0.055, (N // row_h, N // tab_w + 2))[row, (xs // tab_w) % (N // tab_w)]
    gran = _noise(rng, N, 0.9) * 0.045 + _noise(rng, N, 14) * 0.03
    v_sh = 0.84 + tab_var + gran - 0.07 * in_row
    v_sh = np.where(gap_y, v_sh * 0.66, np.where(gap_x, v_sh * 0.74, v_sh))
    h_sh = np.where(gap_y | gap_x, 0.0, 1.0 - 0.35 * in_row) + gran * 1.5
    save('shingle', np.dstack([v_sh, v_sh * 0.995, v_sh * 0.985]), h_sh, strength=2.2)

    # 3. Random-ashlar stacked ledgestone veneer
    ch = 32
    r_idx = y // ch
    off = (r_idx * 73) % 128
    bw = np.where(r_idx % 3 == 0, 96, np.where(r_idx % 3 == 1, 64, 128))
    xu = (x + off)
    c_idx = (xu // bw) % 16
    tone = rng.normal(0, 0.085, (N // ch, 16))[r_idx, c_idx]
    mortar = ((y % ch) < 4) | ((xu % bw) < 4)
    rock = _noise(rng, N, 2.2) * 0.045 + _noise(rng, N, 9) * 0.03
    warm = rng.normal(0, 0.025, (N // ch, 16))[r_idx, c_idx]
    base_st = np.clip(0.84 + tone + rock, 0.55, 1.0)
    rgb_st = np.dstack([base_st + warm, base_st, base_st - warm * 0.8])
    rgb_st[mortar] = [0.68, 0.67, 0.65]
    h_st = np.where(mortar, -0.4, 0.8 + tone * 3.0 + rock * 3.5)
    save('stone', rgb_st, h_st, strength=2.6)

    # 4. American raised-panel 2-car sectional garage door (4 horizontal sections, top window lites)
    gy, gx = np.mgrid[0:N, 0:N]
    v_gar = np.full((N, N, 3), 0.93)
    h_gar = np.ones((N, N)) * 0.5
    # 4 horizontal door sections
    for sec in range(4):
        y0, y1 = sec * 128, (sec + 1) * 128
        v_gar[y0:y0 + 4] = 0.74
        h_gar[y0:y0 + 4] = 0.0
        for col in range(4):
            x0, x1 = col * 128 + 16, (col + 1) * 128 - 16
            py0, py1 = y0 + 18, y1 - 18
            if sec == 0:
                # Top section Stockton window lites (dark reflective glass with white muntins)
                v_gar[py0:py1, x0:x1] = [0.22, 0.27, 0.32]
                mx = (x0 + x1) // 2
                my = (py0 + py1) // 2
                v_gar[py0:py1, mx - 2:mx + 2] = 0.92
                v_gar[my - 2:my + 2, x0:x1] = 0.92
                h_gar[py0:py1, x0:x1] = 0.2
            else:
                # Raised rectangular panel recess groove
                groove = np.zeros((N, N), bool)
                groove[py0:py1, x0:x1] = True
                inner = np.zeros((N, N), bool)
                inner[py0 + 8:py1 - 8, x0 + 8:x1 - 8] = True
                bevel = groove & ~inner
                v_gar[bevel] = 0.82
                h_gar[bevel] = 0.15
                h_gar[inner] = 0.65
    v_gar += (_noise(rng, N, 2.0) * 0.012)[..., None]
    save('garage', v_gar, h_gar, strength=1.8)

    # 5. Colonial 6-over-6 double-hung white sash window atlas (4x2 cells of 256x384)
    cw, ch_w, nx, ny = 256, 384, 4, 2
    A = np.zeros((ny * ch_w, nx * cw, 3))
    R = np.full((ny * ch_w, nx * cw), 0.52)
    frame_c = np.array([0.94, 0.94, 0.92])
    for j in range(ny):
        for i in range(nx):
            k = j * nx + i
            cell = np.ones((ch_w, cw, 3)) * frame_c
            ro = np.full((ch_w, cw), 0.52)
            yy = np.linspace(0, 1, ch_w)[:, None, None]
            sky = np.array([0.14, 0.18, 0.22]) + np.array([0.18, 0.22, 0.27]) * (1.0 - yy) * rng.uniform(0.5, 1.0)
            gl = np.repeat(sky, cw, 1) + 0.012 * _noise(rng, ch_w, 8, cw)[..., None]
            if k % 3 != 2:
                # Subtle interior blinds / warm curtain behind upper or side glass
                xx = np.arange(cw)
                blinds = 0.5 + 0.5 * np.sin(np.arange(ch_w)[:, None] / 5.5)
                tint = np.array([[0.76, 0.75, 0.71], [0.68, 0.65, 0.59], [0.60, 0.64, 0.68]][k % 3])
                amt = (0.32 if k % 2 == 0 else 0.18) * (0.7 + 0.3 * blinds)[..., None]
                gl = gl * (1.0 - amt) + tint * amt
            pad = 18
            cell[pad:ch_w - pad, pad:cw - pad] = gl[pad:ch_w - pad, pad:cw - pad]
            ro[pad:ch_w - pad, pad:cw - pad] = 0.07
            # Meeting rail (middle horizontal sash bar)
            mid_y = ch_w // 2
            cell[mid_y - 6:mid_y + 6, pad - 2:cw - pad + 2] = frame_c * 0.96
            cell[mid_y + 6:mid_y + 9, pad:cw - pad] *= 0.65
            ro[mid_y - 6:mid_y + 6, pad - 2:cw - pad + 2] = 0.5
            # 6-over-6 Colonial muntin bars (2 vertical, 1 horizontal per sash)
            for vx in (pad + (cw - 2 * pad) // 3, pad + 2 * (cw - 2 * pad) // 3):
                cell[pad:ch_w - pad, vx - 3:vx + 3] = frame_c * 0.95
                ro[pad:ch_w - pad, vx - 3:vx + 3] = 0.5
            for hy in (pad + (mid_y - pad) // 2, mid_y + (ch_w - pad - mid_y) // 2):
                cell[hy - 3:hy + 3, pad:cw - pad] = frame_c * 0.95
                ro[hy - 3:hy + 3, pad:cw - pad] = 0.5
            A[j * ch_w:(j + 1) * ch_w, i * cw:(i + 1) * cw] = cell
            R[j * ch_w:(j + 1) * ch_w, i * cw:(i + 1) * cw] = ro
    save('win_us', A, None, rough=R)
suburban()
