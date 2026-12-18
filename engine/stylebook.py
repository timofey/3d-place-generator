"""APT, TOWER, PUB of the district's styles.py, filled up with default looks when config.DEFAULT_LOOKS has apartment / tower (Soviet panel housing).
Houses and public buildings get theirs in buildings.py."""
import district
from looks import A
def looks(osm):
    st = district.part('styles'); apt, tower, pub = (dict(getattr(st, k, {})) for k in ('APT', 'TOWER', 'PUB')); d = district.opt('DEFAULT_LOOKS')
    if d and ('apartment' in d or 'tower' in d):
        skip = getattr(district.part('landmarks'), 'IDS', set()) if 'landmarks' in __import__('sys').modules else set()
        from geo import AREA; inside = AREA.buffer(42)
        for i, t, p in osm.buildings(60):
            if i in apt or i in tower or i in pub or i in skip or not inside.contains(p): continue          # a block beyond the terrain edge would float
            try: n = int(float(t.get('building:levels', 0)))
            except ValueError: n = 0
            num = t.get('addr:housenumber', f'osm{i}')
            if t.get('building') in ('apartments', 'residential', 'dormitory') and n >= 4:
                if n >= 11 and p.area < 900: tower[i] = {**dict(num=num, wall='plain', col='#b8ab96', accent='#b8ab96', balc='#97897a', plinth='#7d7264'), **d.get('tower', {})}
                else: apt[i] = A(num=num, **d.get('apartment', {}))
    return apt, tower, pub
