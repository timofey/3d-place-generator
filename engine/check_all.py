"""python engine/check_all.py [--accept] -> rebuild every district and compare with its last accepted model (districts/<name>/model.sha256).
Run after any change in engine/ or templates/.  Builds repeat byte for byte, so a changed hash means the change reached that district.
--accept stores the new hashes; do that only after looking at the result."""
import hashlib, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); bad = 0; env = {k: v for k, v in os.environ.items() if k != 'DISTRICT'}
for d in sorted(os.listdir(f'{ROOT}/districts')):
    p = f'{ROOT}/districts/{d}'
    if d.startswith('_') or not os.path.exists(f'{p}/data/osm_raw.json'): continue
    r = subprocess.run([sys.executable, f'{ROOT}/engine/build.py', '-d', d], capture_output=True, text=True, env=env)
    if r.returncode: print(f'{d}: BUILD FAILED\n{r.stderr[-1500:]}'); bad += 1; continue
    h = hashlib.sha256(open(f'{p}/out/{d}.glb', 'rb').read()).hexdigest(); f = f'{p}/model.sha256'; old = open(f).read().strip() if os.path.exists(f) else None
    v = subprocess.run([sys.executable, f'{ROOT}/engine/validate.py', '-d', d], capture_output=True, text=True, env=env); bad += v.returncode != 0 or (old != h and '--accept' not in sys.argv)
    if '--accept' in sys.argv: open(f, 'w').write(h+'\n')
    print(f"{d}: {'same' if h == old else 'NEW' if old is None else 'CHANGED'}{' (accepted)' if '--accept' in sys.argv and h != old else ''}; {(v.stdout.strip().splitlines() or [v.stderr[-300:]])[-1]}")
sys.exit(bad > 0)
