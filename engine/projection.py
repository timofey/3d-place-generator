"""Local metric frame: x = east m, y = north m, origin = config.ORIGIN.  Standard library only (shared with Blender)."""
import math
from district import cfg
ORIGIN = cfg.ORIGIN  # lat, lon.  Neighbouring districts of one city must share it, so their models fit together
# WGS84 ellipsoid metres/degree at the origin latitude (sub-0.1% over a few km)
_f = math.radians(ORIGIN[0])
KY = 111132.92 - 559.82 * math.cos(2*_f) + 1.175 * math.cos(4*_f)
KX = 111412.84 * math.cos(_f) - 93.5 * math.cos(3*_f)
CORNERS = cfg.CORNERS
def to_xy(lat, lon): return ((lon-ORIGIN[1])*KX, (lat-ORIGIN[0])*KY)
def to_ll(x, y): return (ORIGIN[0]+y/KY, ORIGIN[1]+x/KX)
def overview():
    """default cameras around the area: name -> (x, y, z, heading, pitch, vertical fov)"""
    P = [to_xy(*c) for c in CORNERS]; cx, cy = (sum(p[i] for p in P)/len(P) for i in (0, 1)); r = max(math.dist(p, (cx, cy)) for p in P)
    v = {n: (cx-math.sin(math.radians(h))*r*1.25, cy-math.cos(math.radians(h))*r*1.25, r*.62, h, -28, 46) for n, h in (('aerial_s', 3), ('aerial_e', 275), ('aerial_n', 183), ('aerial_w', 93))}
    return {**v, 'top': (cx, cy, r*2.4, 0, -89.9, 50)}
