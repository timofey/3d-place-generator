"""Overlay OSM footprints on satellite: data/align.jpg"""
import json, shapely; from PIL import Image, ImageDraw; from geo import *
im = Image.open(f'{DIR}/data/sat.jpg'); W,S,E,N = json.load(open(f'{DIR}/data/rasters.json'))['sat']
f = lambda p: ((p[0]-W)/(E-W)*im.width, (N-p[1])/(N-S)*im.height); d = ImageDraw.Draw(im); o = OSM()
for _,t,p in o.buildings():
    for g in shapely.get_parts(p): d.line([f(q) for q in g.exterior.coords], fill=(255,40,40), width=2)
for _,t,l in o.roads(): d.line([f(q) for q in l.coords], fill=(60,220,255), width=1)
d.line([f(q) for q in AREA.exterior.coords], fill=(255,255,0), width=3)
x0,y0,x1,y1 = AREA.buffer(60).bounds; im.crop((*map(int,f((x0,y1))), *map(int,f((x1,y0))))).save(f'{DIR}/data/align.jpg')
