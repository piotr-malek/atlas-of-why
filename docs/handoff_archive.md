# Handoff archive

Details of finished steps, moved out of `handoff.md` to keep it short. `handoff.md` is still the file to resume from.

- **Step 11 (Seen from space): built and live on the data branch.** First run 49014150206 backfilled Salt Lake (136 scenes, clear image in 80 of 96 months) and Kuttanad (166 scenes, 60 months); release `space-latest` holds both WebPs. Run 49014933843 dispatched for Sri Lanka. CI fixture `tests/fixtures/raw/s2/point=salt-lake/scenes.parquet` is now the real Salt Lake file. Piotr asked (2026-12-12) for all Claude steps that don't wait on his modules, done straight away and in track order.
  - `atlas/space.py`:
    - STAC search on Earth Search via `Http` (POST with `json_body`, follows `next` links).
    - Windowed reads at 20 m of green/swir16/SCL over the 5 km AOI.
    - Clear share from SCL classes 4/5/6/7/11; usable at ≥ 0.7. Water = MNDWI > 0 among clear pixels.
    - WebP of the TCI with a 1–99% stretch.
    - Rows go to `raw/s2/point=<id>/scenes.parquet`; the latest fetch wins per scene.
  - `atlas-data space --root R --out out/space [--new-only]`:
    - Backfill takes the best clear scene per month since 2019, up to 3 tries per month (lowest cloud first), newest months first.
    - Time budget 40 min; the next run resumes. Cap 2 points per run.
    - A moved pin (marker `aoi.json` in the point folder) clears the folder.
    - Without `--new-only`: the last 30 days.
    - Then it renders the WebP of the newest usable scene, named `<point>_<YYYYMMDD>.webp`. `state/space_images.json` says which file is current.
  - Other commands: `space-prune` deletes stale release assets; `export-marts` writes `marts/<name>.json` + `.parquet`.
  - dbt: `stg_s2_scenes` → `int_s2_monthly` → `int_s2_month_vs_typical` (month spine; typical = median of the same month in earlier years; `as_of` var) → `mart_entry_space` (latest scene + `last_12_months` list). 2 unit tests.
  - `seen-from-space.yml` (Sat 04:37 UTC + dispatch): `--new-only` → recent → dbt `+mart_entry_space` → export → upload WebPs to release `space-latest` (created if missing) → publish `raw/s2`, `state`, `marts` → prune → dispatch build-site.
    - `entry-assets` dispatches it.
    - `build-site` checks out `data` and downloads the WebPs named in state into `site/public/space/`.
  - Site:
    - `site/src/data.ts` reads the data branch at build time (`ATLAS_DATA_BRANCH`, default `../data/databranch`).
    - `SpacePanel.astro`: image + caption with attribution, "open water about N%" vs typical, a "no clear view in 14 days" fallback, 12-month SVG line (past year `#0b6fb8` vs dashed gray typical, direct labels, native hover titles), table view.
    - Shown only when the entry's `point_id` has a mart row.
  - Live check from the laptop: Salt Lake 9 Dec 2026 scene, 100% clear, 25% open water; reads take ~2.5 min/scene from the laptop (Actions ~2 s).
  - Done when all 3 gold entries show an image and line; that needs the gold entries (track 2) to exist with `point_id`.

- **Step 13 (static hydrography + halves): done.** Release `hydro-v1` published by static-geo run 49015136767 (halves_check 57/58 in Actions too).
  - `atlas/hydro.py`:
    - `build()` downloads HydroBASINS L12 + HydroRIVERS for HydroSHEDS regions `as`, `au` (Java and eastward) and `eu` (Balochistan), plus Natural Earth 10m marine polygons. It clips them to `[hydro] bbox` and writes GeoParquet `basins.parquet` (108 MB), `rivers.parquet` (DIS_AV_CMS ≥ 5) and `marine.parquet`.
    - `Hydro.locate(lat, lon)`: L12 polygon → ENDO 1/2 = inland; coastal basin (COAST 1) or no basin = sea nearest the point; otherwise the sea nearest the `MAIN_BAS` outlet polygon. Distances use an azimuthal-equidistant projection centred on the target.
    - Then `config/hydro_overrides.yaml` (bbox → half/outlet sea, with a reason).
    - Sea names are compared without case or accents (`norm`); `config/seas.yaml` now lists every Natural Earth sea in the region.
  - Season systems: `System.match` may be a list of blocks. A block needs all its rules; a system needs any block. Delta systems (Indus, Ganges-Brahmaputra, Irrawaddy-Salween) have upstream main-stem anchors plus a delta bbox, because HydroBASINS splits deltas into many small outlet basins.
  - `atlas-data` commands:
    - `static-geo --out hydro`;
    - `halves-check --hydro-dir hydro` (exits 1 below 95%);
    - `hydro --root R --hydro-dir hydro` → `raw/hydro/points.parquet`.
  - dbt `stg_hydro_points` → `mart_entry_place`.
  - Workflows: `static-geo.yml` (dispatch: build → halves-check into the step summary → upload release `hydro-v1`); `entry-assets` downloads `hydro-v1`, runs `hydro` + dbt + export, and publishes `raw/hydro` and `marts`.
  - Site: "Water here drains to the Bay of Bengal, on the Indian Ocean side of Asia." under the map (`placeLine` in `site/src/data.ts`).
  - halves_check:
    - 57/58 (98%) locally; results and miss inspection in `evals/results/halves_check.md`.
    - Labels in `evals/halves_check.yaml` are Claude's proposal, awaiting Piotr's confirmation (they're also part of step 10).
  - Local build: `uv run python -m atlas.data_cli static-geo --out data/hydro --cache spikes/cache/hydrosheds` (zips are cached there).

- **Step 14 (water seasonality): done.** entry-assets run 49015541056 published `raw/hydro`, `raw/jrc`, `mart_entry_place` and `mart_entry_water_seasonality` to the data branch (ERA5 soft-skipped).
  - `atlas/seasonality.py`: JRC GSW seasonality tile per point (`tile_name`, 13–40 MB, cached). The point's 5 km square is read at ~28 m. Stats within 500 m and 2 km (circles): water / permanent (12 months) / seasonal share, median months, months at the pin, overlay bounds. Overlay WebP (lossless RGBA) in 5 classes (1–3, 4–6, 7–9, 10–11, all year) on a validated blue ramp `#84b8dd → #0b4374`. Output `raw/jrc/point=<id>/stats.parquet` + `overlay.webp` (a few KB, so on the data branch, not a release).
  - `atlas-data seasonality --root R` (new or moved points via `state/jrc.json`, keyed on pin + AOI).
  - dbt `stg_jrc_stats` → `mart_entry_water_seasonality` (one row per point, both radii, `overlay_bounds`). Fixture `tests/fixtures/raw/jrc/point=salt-lake/stats.parquet`.
  - `entry-assets` runs it, builds and exports `mart_entry_place` + `mart_entry_water_seasonality`, and publishes `raw/jrc`. `build-site` copies the overlays to `site/public/overlays/<id>.webp`.
  - Site:
    - The "Seen from space" box (now in `[slug].astro`; `SpacePanel` is its satellite part) adds: "Within 2 km of the pin, water covers about 48% of the ground in an average year: 3% all year round and 45% for part of the year (typically 4 months). At the pin itself, water lies about 6 months a year." (Kuttanad's real numbers.)
    - `LazyMap` takes `overlay` (image source + nearest-resampled raster layer) and shows a legend.
    - **Not checked visually:** headless Chrome renders no WebGL map here. Check the overlay on the live site after the next build.
  - Gold numbers within 2 km: Salt Lake 31% water (11% permanent), Kuttanad 48% (45% seasonal, about 4 months), Sri Lanka tanks 21% (15% permanent).

