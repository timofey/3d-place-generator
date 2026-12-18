---
name: new-district
description: >-
  Start or continue a real-scale 3D model of a city district in this repo —
  scaffold the folder, download map data, capture Google Maps / Street View
  reference photos via Antigravity's browser subagent, style buildings, build,
  compare with photos, and commit. Use when the user wants to add another city,
  town, district, or microdistrict, or to continue one under districts/.
---

# Model a district (Antigravity)

Read `AGENTS.md` first. If `districts/<name>/` already exists, read its `PROGRESS.md` and continue from there instead of scaffolding.
Run Python as `.venv/bin/python` from the repo root and pass `-d <name>`.

## 0. Set up once
If `.venv` is missing: `uv venv .venv && uv pip install --python .venv -r requirements.txt`, or `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`.
Renders, comparisons and the hole check need `blender` on the PATH (tested with 5.2); GIFs also need `ffmpeg`. Without Blender you can still build and use the browser viewer. Tell the user what is missing instead of skipping it silently.

## 1. Agree the area
You need the corner coordinates in order round the area, and the city. If the user only names a place, look up its boundary (OSM, bounding streets), propose corners and say which streets they follow. About 0.5-1 km² is a good first size. Name the folder `<city>-<district>` in lowercase latin letters, digits, and dashes.
If the repo already has a district of that city, pass `--same-city-as <district>`, so `ORIGIN` and `ELEVATION0` line up.
After creating a new district, add a row for it to the progress-file table in `AGENTS.md`.

## 2. Own workspace
Work on branch `district/<name>`, in its own git worktree when another session may be active (commands in `AGENTS.md`, "Working in parallel").

## 3. First draft, no hand work
```sh
.venv/bin/python engine/new_district.py <name> --title "..." --city "..." --corners "lat,lon lat,lon lat,lon lat,lon" [--same-city-as <district>] [--look houses|panel]
```
Download map data (separate from local build steps — these need network access; try sandboxed first and only retry a blocked download command outside the sandbox):
```sh
.venv/bin/python engine/fetch_osm.py -d <name>
.venv/bin/python engine/fetch_tiles.py -d <name>
```
Run the local build and render draft views (use `set -o pipefail` whenever piping `build.py`):
```sh
for s in atlases check_align detect_trees build validate; do .venv/bin/python engine/$s.py -d <name> || break; done
blender -b -P engine/render.py -- -d <name> aerial_s aerial_e
```
- `--look houses` (default) suits places with pitched-roof houses; `--look panel` suits Soviet panel districts. Both are only a starting point.
- New city: `build.py` prints `ELEVATION0`; copy it into `districts/<name>/config.py` straight away.
- Inspect `districts/<name>/data/align.jpg` and the draft renders with `read_file`: OSM outlines must sit on buildings at ground level, while roofs lean. If roofs are shifted from their outlines, set `TREES['lean']` (metres per metre of height) in `config.py`.
- Show the user the draft (renders or the viewer), say what is guessed, and ask what to improve first. Commit it.

## 4. Streets
Fill `STREETS`, `UNDERPASSES`, and `PAINTED_ISLANDS` in `districts/<name>/config.py`. Measure carriageway widths from the spacing of opposite one-way OSM lines.

## 5. Photos and browser research (Antigravity)
Never scrape Google Maps or Street View with `curl`, `wget`, or headless scripts. Use Antigravity's built-in **`browser` subagent** (`invoke_subagent` with `TypeName: "browser"` and `Model: "flash"`, unless the user asks for another model) for all interactive browsing: Street View panoramas, Google Maps place cards / visitor photos / satellite views, Google Image Search, and JS-rendered websites. Use `search_web` directly for fast text searches (e.g. finding official school, clinic, or municipal URLs and addresses) before opening pages in the browser.

### Capturing Street View frames (`refs/streetview/`)
1. Generate candidate camera spots for large buildings:
   ```sh
   .venv/bin/python engine/plan_views.py -d <name>
   ```
   This writes `districts/<name>/data/views.json` with Street View URLs (`https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=LAT,LON&heading=H&pitch=P&fov=F`, where `fov` is **vertical**).
2. Delegate views to the `browser` subagent in small batches (5–10 URLs per turn), reusing the **same** browser subagent via `send_message` for subsequent Google Maps / Street View batches so it keeps the open session and consent state (leave it idle when done; do not kill it between batches).
3. Instruct the `browser` subagent to:
   - Open each URL, dismiss consent banners if shown, collapse sidebars/overlays that hide the building, and wait ~5 s after load for panorama tiles to sharpen.
   - Prefer leaf-off dates in Street View's "See more dates" picker (e.g. winter or early spring such as March 2021) when foliage blocks the facade.
   - Capture full-resolution screenshots (saved to distinct files in its `browser_sandbox` when taking multiple frames in one turn) and report for each view: view index/name, saved screenshot path, final URL (Google snaps 5–20 m to the nearest panorama, or shows no coverage), capture date, and any obstructions.
   - If only one screenshot path is returned per turn, step through views one by one via `send_message` on the same subagent and copy each frame out as it arrives.
4. Because the `browser` subagent has no shell and cannot write into the repository, inspect each saved screenshot with `read_file` and copy/convert verified frames into `districts/<name>/refs/streetview/<NNN>.jpg` (zero-padded 3-digit JPEG).
5. Record each frame's `number lat,lon,heading,pitch,fov short_name` line in `RAW` inside `districts/<name>/references.py` and run:
   ```sh
   .venv/bin/python engine/index_refs.py -d <name>
   ```

### Visitor photos, satellite views, and institution sites (`refs/features/`)
For schools, kindergartens, parks, monuments, and courtyards without Street View:
1. Run `search_web` to locate the institution's official site, local news, or exact name/address.
2. Ask the `browser` subagent to:
   - Open Google Maps at the building's coordinates/name and inspect the place card's **Photos** tab (visitor photos).
   - Switch to Google Maps **Satellite** view (`@LAT,LON,120m` — see `AGENTS.md` for pixel-to-metre scale) to check courtyards, roof layouts, porches, and playgrounds.
   - Browse Google Images or the institution's official gallery for clear facade photos.
   - Download or screenshot verified photos into its sandbox/downloads folder and return the saved file paths.
3. Copy verified images into `districts/<name>/refs/features/` and register any camera-matched shots in `EXTRA` in `districts/<name>/references.py`, then re-run `engine/index_refs.py -d <name>`.
4. **Always verify every photo against the OSM footprint and satellite view** — map sites frequently mix up buildings with the same number or name.

### Rules for browser sessions
- Never attempt to solve or bypass CAPTCHAs or anti-bot checks. If Google Maps shows a CAPTCHA, login wall, or browser access prompt, stop and ask the user to complete it in the browser pane, then resume the same `browser` subagent with `send_message`.
- If a session explicitly has Chrome DevTools MCP tools active, those may also be used; otherwise always use the built-in `browser` subagent.
- Keep all reference photos (`districts/*/refs/streetview/` and `refs/features/`) out of git (they are git-ignored for licensing).

## 6. Looks, then landmarks
- `styles.py`: one entry per block; record the checked sides in `seen`. Reuse typical details between similar buildings and give each a few features of its own.
- `signage.py`, then `.venv/bin/python engine/atlases.py -d <name>`. Parks, schools, and monuments go in `landmarks.py` and the files it imports; plan polygons in `layout.py`. The files in `districts/_template/` list what is possible.
- A building type that other towns will also have belongs in `templates/`, not in the district folder.

## 7. Check every round
Run with `set -o pipefail`:
```sh
.venv/bin/python engine/build.py -d <name>
.venv/bin/python engine/validate.py -d <name>       # must report 0 problems
.venv/bin/python engine/check_holes.py -d <name>    # after template or landmark geometry changes; ~0 expected
.venv/bin/python engine/compare.py -d <name> <refs>
```
Inspect the side-by-side comparison images in `districts/<name>/out/compare/` with `read_file`. Re-run `detect_trees.py -d <name>` after layout changes.
After any change in `engine/` or `templates/`, run `.venv/bin/python engine/check_all.py`: other districts must report `same`, unless the change is intended for them too.
To preview interactively, start `.venv/bin/python engine/viewer/serve.py` as a background daemon (`IsDaemon: true`) and optionally open the printed `localhost` URL in the `browser` subagent.

## 8. Before ending
Update `districts/<name>/PROGRESS.md` (including status line, date, checked vs. assumed coverage, and quirks), run `.venv/bin/python engine/check_all.py --accept` if the results are as intended, and commit. Tell the user what was checked against photos and what is assumed.
