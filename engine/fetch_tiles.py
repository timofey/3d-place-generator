"""Download + mosaic satellite (Esri World Imagery) and DEM (Terrarium) tiles for the model extent.
Outputs data/sat.jpg, data/dem.npy and data/rasters.json (local-metre bounds of each raster)."""
import io, json, math, os, time, numpy as np, requests
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from geo import *
x0,y0,x1,y1 = AREA.buffer(220).bounds
S = requests.Session(); S.headers['User-Agent'] = 'osm-3d-model/0.1'
CACHE = f'{DIR}/data/tiles'; os.makedirs(CACHE, exist_ok=True)
def tx(lon, z): return (lon+180)/360*2**z
def ty(lat, z): r = math.radians(lat); return (1-math.asinh(math.tan(r))/math.pi)/2*2**z
def tlat(y, z): return math.degrees(math.atan(math.sinh(math.pi*(1-2*y/2**z))))
def get(url, fn):
    p = f'{CACHE}/{fn}'
    if not os.path.exists(p):
        for k in range(4):
            r = S.get(url, timeout=30)
            if r.ok: open(p, 'wb').write(r.content); break
            time.sleep(1+k)
        else: raise RuntimeError(f'{r.status_code} {url}')
    return Image.open(p).convert('RGB')
def mosaic(name, url, z):
    (la0, lo0), (la1, lo1) = to_ll(x0, y0), to_ll(x1, y1)
    X0, X1, Y0, Y1 = int(tx(lo0,z)), int(tx(lo1,z)), int(ty(la1,z)), int(ty(la0,z))
    im = Image.new('RGB', ((X1-X0+1)*256, (Y1-Y0+1)*256))
    jobs = [(x, y) for x in range(X0, X1+1) for y in range(Y0, Y1+1)]
    with ThreadPoolExecutor(4) as ex:
        for (x, y), t in zip(jobs, ex.map(lambda j: get(url.format(z=z, x=j[0], y=j[1]), f'{name}_{z}_{j[0]}_{j[1]}'), jobs)):
            im.paste(t, ((x-X0)*256, (y-Y0)*256))
    W, N = to_xy(tlat(Y0, z), X0/2**z*360-180); E, So = to_xy(tlat(Y1+1, z), (X1+1)/2**z*360-180)
    print(name, z, len(jobs), 'tiles', im.size, f'{(E-W)/im.width:.2f} m/px'); return im, [W, So, E, N]
sat, sb = mosaic('esri', 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', 18)
sat.save(f'{DIR}/data/sat.jpg', quality=92)
dem, db = mosaic('dem', 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png', 14)
d = np.asarray(dem, float); d = d[...,0]*256+d[...,1]+d[...,2]/256-32768
np.save(f'{DIR}/data/dem.npy', d.astype('f4')); json.dump(dict(sat=sb, dem=db), open(f'{DIR}/data/rasters.json', 'w'))
print('dem range', d.min(), d.max())
