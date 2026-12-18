"""python engine/build.py [-d DISTRICT] -> districts/<name>/out/<name>.glb + viewer.json"""
import json, os, time; t = time.time()
import district; from district import DIR, GLB, NAME, opt
import ground, markings, buildings, features, trees; from glb import Scene
LM = district.part('landmarks')
S = Scene(); ground.build(S); markings.build(S); print(f'ground {time.time()-t:.1f}s')
buildings.build(S, getattr(LM, 'IDS', set())); hasattr(LM, 'build') and LM.build(S); features.build(S); trees.build(S); print(f'buildings {time.time()-t:.1f}s')
os.makedirs(f'{DIR}/out', exist_ok=True); S.write(GLB)
from geo import AREA
r = (AREA.area/3.1416)**.5; c = AREA.centroid; auto = {'Overview': (c.x, c.y-r*1.6, r*.9, c.x, c.y, 0)}
json.dump(dict(id=NAME, title=opt('TITLE', NAME), city=opt('CITY', ''), places={**auto, **opt('PLACES', {})}), open(f'{DIR}/out/viewer.json', 'w'), ensure_ascii=False); print(f'{time.time()-t:.1f}s')
