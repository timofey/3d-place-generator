"""python engine/new_district.py NAME --title T --city C --corners "lat,lon lat,lon lat,lon lat,lon" [--same-city-as DISTRICT] [--look houses|panel]
Creates districts/NAME from districts/_template.  Corners go round the area in order.  --same-city-as copies ORIGIN and ELEVATION0 so the models line up.
--look: houses = pitched roofs, plain kerbs (default); panel = Soviet panel housing, striped kerbs, yellow zebras, whitewashed trunks."""
import argparse, ast, os, re, shutil, sys, datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('name'); p.add_argument('--title', required=True); p.add_argument('--city', required=True); p.add_argument('--corners', required=True); p.add_argument('--same-city-as'); p.add_argument('--look', choices=('houses', 'panel'), default='houses'); a = p.parse_args()
if not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', a.name): sys.exit('name: lower-case latin letters, digits and dashes, for example gaithersburg-kentlands')
D = f'{ROOT}/districts/{a.name}'
if os.path.exists(D): sys.exit(f'{D} exists')
C = [tuple(map(float, q.split(','))) for q in a.corners.split()]
if len(C) < 3 or not all(len(q) == 2 and -90 < q[0] < 90 for q in C): sys.exit('corners: at least three "lat,lon" pairs separated by spaces')
org, elev = (round(sum(q[0] for q in C)/len(C), 4), round(sum(q[1] for q in C)/len(C), 4)), None
if a.same_city_as:
    v = {t.id: n.value for n in ast.parse(open(f'{ROOT}/districts/{a.same_city_as}/config.py').read()).body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}; org, elev = ast.literal_eval(v['ORIGIN']), ast.literal_eval(v['ELEVATION0'])
    if elev is None: sys.exit(f'{a.same_city_as} has ELEVATION0 = None. Build it and copy the printed value into its config first')
shutil.copytree(f'{ROOT}/districts/_template', D); rep = dict(__TITLE__=repr(a.title), __CITY__=repr(a.city), __ORIGIN__=repr(org), __ELEVATION__=repr(elev), __CORNERS__='['+', '.join(map(repr, C))+']', __LOOKS__='dict(houses=True, public=True)' if a.look == 'houses' else 'dict(apartment={}, tower={}, public=True)', __POST_SOVIET__=repr(a.look == 'panel'))
s = open(f'{D}/config.py').read()
for k, v in rep.items(): s = s.replace(k, v)
open(f'{D}/config.py', 'w').write(s); g = open(f'{D}/PROGRESS.md').read().replace('<District>, <City>', f'{a.title}, {a.city}').replace('YYYY-MM-DD', datetime.date.today().isoformat()); open(f'{D}/PROGRESS.md', 'w').write(g)
print(f'created districts/{a.name}.  Next: fetch_osm.py, fetch_tiles.py, atlases.py, detect_trees.py, build.py, all with -d {a.name}')
