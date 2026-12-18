"""Which district are we building?  Import this first (geo.py does).  Standard library only: Blender's Python loads it too.
Chosen by: -d NAME / --district NAME, else $DISTRICT, else the current folder, else the only district there is.
Adds engine/, templates/ and the district folder to sys.path, so district files import engine modules by plain name."""
import importlib, os, sys, types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def names(): b = f'{ROOT}/districts'; return sorted(d for d in os.listdir(b) if not d.startswith('_') and os.path.exists(f'{b}/{d}/config.py'))
def _pick():
    a = sys.argv; i0 = a.index('--')+1 if '--' in a else 1                        # after '--' when run by Blender
    for i in range(i0, len(a)-1):
        if a[i] in ('-d', '--district'): n = a[i+1]; del a[i:i+2]; return n
    if os.environ.get('DISTRICT'): return os.environ['DISTRICT']
    r = os.path.relpath(os.getcwd(), f'{ROOT}/districts').split(os.sep)[0]
    if r in names(): return r
    if len(names()) == 1: return names()[0]
    if not names(): sys.exit('No district yet.  Create one:  python engine/new_district.py NAME --title T --city C --corners "lat,lon lat,lon lat,lon"')
    sys.exit('Several districts: add -d NAME.  Available: '+', '.join(names()))
NAME = _pick(); DIR = f'{ROOT}/districts/{NAME}'
if NAME not in names(): sys.exit(f'No district {NAME!r} (needs districts/{NAME}/config.py).  Available: '+', '.join(names()))
os.environ['DISTRICT'] = NAME                                                   # child processes build the same district
_mods = lambda d: {f[:-3] for f in os.listdir(d) if f.endswith('.py')}
_clash = _mods(DIR) & (_mods(f'{ROOT}/engine') | _mods(f'{ROOT}/templates') | set(sys.stdlib_module_names))
if _clash: sys.exit(f'districts/{NAME}: rename {", ".join(sorted(_clash))}.py, the name is taken by the engine, templates or Python')
for _p in (DIR, f'{ROOT}/templates', f'{ROOT}/engine'): _p in sys.path and sys.path.remove(_p); sys.path.insert(0, _p)
def part(name):
    """optional district module; an empty namespace when the district has no such file"""
    if not os.path.exists(f'{DIR}/{name}.py'): return types.SimpleNamespace()
    return importlib.import_module(name)
cfg = part('config')
def opt(key, default=None): return getattr(cfg, key, default)
GLB, BLEND = f'{DIR}/out/{NAME}.glb', f'{DIR}/out/{NAME}.blend'
def texture(fn, ext):
    """district textures (signs, posters, icons) win over the shared ones; None if missing"""
    return next((p for p in (f'{DIR}/textures/{fn}.{ext}', f'{ROOT}/engine/textures/{fn}.{ext}') if os.path.exists(p)), None)
