---
name: new-district
description: Start or continue a real-scale 3D model of a city district in this repo - scaffold the folder, download map data, capture reference photos, style buildings, build, compare with photos and commit. Use when the user wants to add another city, town, district or microdistrict, or to continue one under districts/.
---

# Model a district

Read `AGENTS.md` first. If `districts/<name>/` exists, read its `PROGRESS.md` and continue from there instead of scaffolding.
Run Python as `.venv/bin/python` from the repo root and pass `-d <name>`.

## 0. Set up once
If `.venv` is missing: `uv venv .venv && uv pip install --python .venv -r requirements.txt`, or `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.
Renders, comparisons and the hole check need `blender` on the PATH (tested with 5.2); GIFs also need `ffmpeg`. Without Blender you can still build and use the browser viewer. Tell the user what is missing instead of skipping it silently.

## 1. Agree the area
You need the corner coordinates in order round the area, and the city. If the user only names a place, look up its boundary (OSM, bounding streets), propose corners and say which streets they follow. About 0.5-1 km² is a good first size. Name the folder `<city>-<district>` in latin letters.
If the repo already has a district of that city, use `--same-city-as`, so the models line up.

## 2. Own workspace
Work on branch `district/<name>`, in its own git worktree when another session may be active (commands in `AGENTS.md`, "Working in parallel").

## 3. First draft, no hand work
```sh
.venv/bin/python engine/new_district.py <name> --title "..." --city "..." --corners "lat,lon lat,lon lat,lon lat,lon" [--same-city-as <district>] [--look houses|panel]
for s in fetch_osm fetch_tiles atlases check_align detect_trees build validate; do .venv/bin/python engine/$s.py -d <name> || break; done
blender -b -P engine/render.py -- -d <name> aerial_s aerial_e
```
- `--look houses` (default) suits places with pitched-roof houses; `--look panel` suits Soviet panel districts. Both are only a starting point.
- New city: `build.py` prints `ELEVATION0`; copy it into `config.py` straight away.
- Look at `data/align.jpg`: OSM outlines must sit on the buildings at ground level, while roofs lean. If roofs are shifted from their outlines, set `TREES['lean']` (metres per metre of height).
- Add a row to the progress-file table in `AGENTS.md`. Show the user the draft (renders, or `engine/viewer/serve.py`), say what is guessed, and ask what to improve first. Commit it.

## 4. Streets
Fill `STREETS`, `UNDERPASSES`, `PAINTED_ISLANDS` in `config.py`. Measure carriageway widths from the spacing of opposite one-way OSM lines.

## 5. Photos
`plan_views.py -d <name>` lists Street View camera spots per large building. Capture them by hand or in a browser the user lets you control (never with a scraper), copy the frames to `refs/streetview/`, add the poses to
`references.py`, run `index_refs.py`. For schools, parks and monuments also try visitor photos, image search and the institution's own site.
Check every photo against the footprint: map sites mix up buildings. Photos stay out of git.

## 6. Looks, then landmarks
- `styles.py`: one entry per block; record the checked sides in `seen`. Reuse typical details between similar buildings and give each a few features of its own.
- `signage.py`, then `atlases.py`. Parks, schools and monuments go in `landmarks.py` and the files it imports; plan polygons in `layout.py`. The files in `districts/_template/` list what is possible.
- A building type that other towns will have belongs in `templates/`, not in the district.

## 7. Check every round
`build.py`, `validate.py` (0 problems), `compare.py -d <name> <refs>`, then look at the pictures. Re-run `detect_trees.py` after layout changes.
After any change in `engine/` or `templates/`: `check_all.py`. Other districts must say `same`, unless the change was meant for them too.

## 8. Before ending
Update `districts/<name>/PROGRESS.md`, run `check_all.py --accept` if the results are as intended, and commit. Tell the user what was checked and what is assumed.
