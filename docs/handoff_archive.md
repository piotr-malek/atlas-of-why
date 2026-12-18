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

## Step 6 detail (moved 2026-12-13)

- **Step 6 (Claude's half): done; waiting on Piotr's task 1 (issue #3).**
  - `data` branch exists on GitHub (orphan, README only).
  - `atlas-data` commands:
    - `publish` (own paths only, fetch → rebase → push, 8 retries; writes `published=` to `$GITHUB_OUTPUT`);
    - `report-failure` / `report-success` (one open issue per workflow);
    - `era5 --root <data checkout> [--new-only]`.
  - Per-source point state: `state/<source>.json` on the data branch holds a fingerprint per point (ERA5 keys on the pin only); `atlas/pointstate.py`.
  - `--new-only` backfills new or moved points, capped by `max_new_points_per_run`; a moved point's folder is cleared first. Without the flag, it refreshes points already backfilled.
  - While the extractor is a stub, the command prints `::notice::skipped` and exits 0.
  - ERA5 contract: `atlas/contracts/era5.py`. Stub: `atlas/sources/era5.py` (Piotr's).
  - Fixtures: `tests/fixtures/era5/` (Salt Lake, recorded 2026-12-12).
  - Tests for Piotr: `tests/yours/test_era5.py`, 14 tests. While a function raises NotImplementedError its tests are skipped (`tests/yours/conftest.py`). A throwaway reference implementation passed all 14, so the tests are achievable; it was not committed.
  - dbt: `dbt/` (dev and ci targets; source `raw.era5` reads `$ATLAS_RAW/era5/point=*/*.parquet`, default `../tests/fixtures/raw`; freshness 8/10 days).
    - Run it from `dbt/`: `uv run --group dbt dbt build --target ci --profiles-dir .`.
    - No models yet. The CI fixture Parquet for task 2 will be written by Piotr's `write()`.
  - Workflows:
    - `entry-assets.yml` (push to `config/points.yaml` or dispatch; `era5 --new-only`) and `weekly-refresh.yml` (Wed 02:43 UTC: `--new-only` first for capped leftovers, then the refresh).
    - Both publish `raw/era5` + `state`, dispatch `build-site` when something was published, and report failure/success.
    - A dispatched `entry-assets` run (49012199471) went green: skip notice, nothing published.
  - Step 6 is done when Piotr's extractor lands and a dispatch writes Salt Lake Parquet to `data`.

## Step 16 detail (moved 2026-12-13)

- **Step 16 (heartbeat): done; 4-week unattended clock started 2026-12-12 (ends 2027-01-09).** First run 49015942715: "stale: none; failing: 0; re-enabled: 0", created issue #4 "Weekly heartbeat". Live site checked 2026-12-12: the Kuttanad sample shows the drains line (Laccadive Sea), the space panel and the water line; `overlays/kuttanad.webp`, the space image and `/dbt/` return 200. The overlay on the WebGL map is still unchecked by eye (headless Chrome draws no map): Piotr, open the sample page once.
  - Freshness (`atlas/freshness.py`): per weekly or quarterly source in `[freshness.sources]` (settings.toml), it reads the data branch's own Parquet. The age is for the stalest point. Status is ok / warn (> 8 d) / error (> 10 d; quarterly 95 / 100); "not started" when no files exist yet.
  - `atlas-data freshness --root R` writes `freshness.json`, `marts/mart_freshness.json` and `STATUS.md` on the data branch. Freshness is Python rather than a dbt model, so sources nobody has written yet can't break it; the dbt sources also carry `freshness:` configs.
  - `atlas-data heartbeat --root R --main .`:
    - re-enables only workflows in state `disabled_inactivity`;
    - comments the table, re-enabled workflows, open failure issues and days since the last commit on the "Weekly heartbeat" issue (label `heartbeat`, created if missing);
    - pushes a summary via ntfy;
    - outputs `commit_status=true` when `main` has been quiet ≥ 45 days. The workflow then commits `STATUS.md` to `main` (C6).
  - `atlas/notify.py`: Apprise; targets from `NTFY_TOPIC` (→ `ntfys://topic`) and/or `APPRISE_URLS`. It sends nothing when unset. `report-failure` now pushes too and returns the new issue number.
  - `heartbeat.yml` (Mon 07:21 UTC). Scheduled workflows (weekly-refresh, seen-from-space, heartbeat) ping healthchecks.io `/start`, success and `/fail` when their `HC_*` secret is set.
  - `build-site` builds static dbt docs (`dbt docs generate --static --empty-catalog --target ci`) to `/dbt/`; it now also triggers on `dbt/**`.
  - README: mermaid architecture diagram, links (site, dbt docs, STATUS.md on the data branch), workflow table, data credits.
  - Fixed: the build-site overlay copy failed when no overlays existed (`[ -f ] &&` as the loop's last command).

## Steps 4–21 detail (moved 2026-12-16)

- **Step 4 (laptop core): done.** `atlas init` (idempotent migrations + reference data from config), `atlas status` (tables, runs per step, stale outputs), `atlas smoke` (live gemma4:26b JSON answer + bge-m3 embedding, logged in `runs`; second call served from the run log). Modules: `db.py`, `migrations/001_initial.sql`, `http.py` (UA, per-host rate limit, retries + Retry-After, base64 disk cache), `runs.py` (`run_once` keyed on step + entity + input hash + prompt version + model), `llm.py` (versioned prompt files, Ollama `/api/chat` with JSON-schema `format`, one retry on invalid JSON), `embed.py`. 30 tests. On the laptop run the CLI as `uv run python -m atlas …` (see CLAUDE.md Mac quirk). Deferred: embedding model choice (needs gold sources, track 2) and the MTP benchmark (only if dossiers are too slow).
- Ollama facts: the native API honours `num_ctx` on the MLX runner (checked with `ollama ps`); the MTP variant is not installed, benchmark it only if dossiers are too slow.
- **Step 6 (Claude's half): done; waiting on Piotr's task 1 (issue #3).** `data` branch, `atlas-data publish` / `report-failure` / `report-success` / `era5`, per-source point state (`atlas/pointstate.py`), ERA5 contract + stub + 14 tests (`tests/yours/test_era5.py`, skipped while stubbed), dbt skeleton (run from `dbt/`: `uv run --group dbt dbt build --target ci --profiles-dir .`), `entry-assets.yml` and `weekly-refresh.yml`. Done when a dispatch writes Salt Lake ERA5 Parquet to `data`. Details: `docs/handoff_archive.md`.

- **Step 8 (Claude's half): done; waiting on Piotr's task 2 (issue #5, needs task 1 for real data).**
  - Contract: `dbt/models/_climate.yml` (stg_era5_daily, int_climate_normals, mart_entry_climate, mart_entry_facts; 4 unit tests with `enabled: false` until his models exist); row contracts `atlas/contracts/marts.py`; fixture marts `tests/fixtures/marts/` from real ERA5 (1991–2020 + Dec 2025–Dec 2026), made by a throwaway reference implementation that passed all 4 unit tests (not committed).
  - Season start [C42] = month after the driest normal month (Salt Lake Jan, Kuttanad Feb); season and 90-day figures are null until recent data reaches back to the span start.
  - `export-marts` validates contracted marts and skips marts not built yet (or no dbt DB). `entry-assets` and `weekly-refresh` build + export + publish both marts (weekly-refresh now publishes `marts`).
  - Site: `ClimatePanel.astro` ("The year here": rain bars, night-low to day-high ranges, rain-year-to-date line, table, as-of and stale note, Open-Meteo/Copernicus credit) and the rainy-months line in "When to see it" (`rainyMonthsLine`, ≥ 150 mm = `CLIMATE` in `site.ts`). Shows once `marts/mart_entry_climate.json` exists on the data branch.
  - `atlas sync [--no-push]` (`atlas/sync.py`): commits and pushes `config/points.yaml` alone when changed (refuses off main or over unpushed commits), fetches the data branch into `data/databranch` (shallow, reset to origin), loads `marts/*.parquet` as tables, copies facts into `data_facts`, mirrors points, lists warn/error sources from `freshness.json`.

- **Step 12 (Claude's half): done; waiting on Piotr's task 3 (issue #6: GloFAS extractor, then dbt).**
  - Extractor contract `atlas/contracts/glofas.py` (history from 1997-01-01, 60-day refresh, 90-day forecast), stub `atlas/sources/glofas.py`, 16 tests `tests/yours/test_glofas.py` on Kuttanad responses recorded 2026-12-13 (`tests/fixtures/glofas/`); a throwaway reference passed all 16. `atlas-data glofas [--new-only]` keyed on the river point; both workflows run it and publish `raw/glofas`. dbt sources `raw.glofas` (history + year files) and `raw.glofas_forecast`.
  - dbt contract `dbt/models/_pulse.yml` (stg_glofas_daily, stg_glofas_forecast, int_discharge_climatology, mart_entry_pulse; 3 disabled unit tests); `climatology_window_days` and `river_ratio_max` are vars in `dbt_project.yml`.
  - [C40]: `atlas-data hydro` adds `river_reach_id/cms/km` (largest reach ≥ 5 m³/s within 5 km of the cell the flood API snapped to, from `history.parquet`, else the configured river point). My `mart_entry_river_snap` (disabled until stg_glofas_daily exists; warn test on `ok`). Real ratios: Kuttanad 0.36, Salt Lake 0.73, Sri Lanka 0.37.
  - Site: `RiverPanel.astro` in "The year here" (usual range p10–p90, typical, last 60 days, forecast, This week, table), river peak/low line in "When to see it"; shown only where the snap is ok. Fixtures `tests/fixtures/marts/mart_entry_pulse.json`, `mart_entry_river_snap.json` (real data, throwaway reference passed all 4 unit tests).
  - `pulse_physics` eval: `atlas/pulse_physics.py`, `atlas-data pulse-physics --root data/databranch` (after `atlas sync`) writes `evals/results/pulse_physics.md`. Fixtures: both rivers peak 1 month after the wettest month.

- **Step 11 (Seen from space): built and live on the data branch.** First run 49014150206 backfilled Salt Lake (136 scenes, clear image in 80 of 96 months) and Kuttanad (166 scenes, 60 months); release `space-latest` holds both WebPs. Run 49014933843 dispatched for Sri Lanka. CI fixture `tests/fixtures/raw/s2/point=salt-lake/scenes.parquet` is now the real Salt Lake file. Piotr asked (2026-12-12) for all Claude steps that don't wait on his modules, done straight away and in track order.
  - Details: `docs/handoff_archive.md`.

- **Step 13 (static hydrography + halves): done.** Release `hydro-v1` published by static-geo run 49015136767 (halves_check 57/58 in Actions too).
  - Details: `docs/handoff_archive.md`.

- **Step 14 (water seasonality): done.** entry-assets run 49015541056 published `raw/hydro`, `raw/jrc`, `mart_entry_place` and `mart_entry_water_seasonality` to the data branch (ERA5 soft-skipped).
  - Details: `docs/handoff_archive.md`.

- **Step 16 (heartbeat): done; 4-week unattended clock 2026-12-12 → 2027-01-09.** `atlas/freshness.py` + `atlas-data freshness` (freshness.json, mart_freshness, STATUS.md on the data branch), `atlas-data heartbeat` (re-enables workflows disabled for inactivity, comments on issue #4 "Weekly heartbeat", ntfy push via `atlas/notify.py`, commits STATUS.md to main after 45 quiet days), `heartbeat.yml` Mon 07:21 UTC, healthchecks.io pings when `HC_*` secrets exist, dbt docs at `/dbt/`. Piotr: open the Kuttanad sample page once to check the water overlay on the map by eye. Details: `docs/handoff_archive.md`.

- **Step 20 (travel advice): done.**
  - `atlas/advice.py`: GOV.UK content API (`/api/content/foreign-travel-advice/<slug>`); `config/scope.yaml` `govuk_slug` where the slug isn't the country name (MO → `macao`). Stores alert_status, the "Areas where FCDO advises against travel" summary and the URL in the `advice` table.
  - `advice.effect(con, slug, country, now)` → go_with_locals, travel_nudges, reason, stale (> 90 days, `STALE_DAYS`). Whole-country warning blocks; none allows; parts needs an ok/avoid decision per entry (with the quoted advice text), which lapses when the advice fingerprint changes. Cards (step 18/19) and publish (step 27) call it.
  - CLI: `atlas advice COUNTRY`, `--all`, `--status`, `--entry SLUG --decision ok|avoid --quote "..."`. `atlas status` lists countries with advice older than 90 days or never fetched.
  - Live run 2026-12-12, all 24 countries: "parts" for PK, IN, BD, MM, TH, LA, KH, MY, PH; the rest none.

- **Step 21 (expand, gather, chunk): done; live check on Kuttanad 2026-12-13.** Final run: expand 18 s, gather 61 s (25 sources: wikipedia 7 incl. Malayalam, other 7, scholarly 4, official 3, press 3, travel 1), chunk kept 120 of 195 (≤ 12 per source). Fixes from the check: local wikis ranked by article length (config order had picked Tamil and Telugu over Malayalam); admin-area (P131) articles are read but their references skipped; `chunk_cap_per_source = 12` (a census PDF had taken 51 of 120); HTTP caps Retry-After at 120 s, reference pages get 1 retry / 20 s, a host that failed every attempt is skipped for the run (the first gather took 935 s).
  - `atlas dig QUESTION_ID [--until expand|gather|chunk] [--refresh]`. The question must exist in `questions` with its hotspot in `hotspots`. The local DB has `gold-kuttanad` (Q1435109) as the first test row.
  - expand (`atlas/dig.py`, prompt `expand-1`): 4–10 sub-questions, 2–4 OpenAlex queries and ≤ 5 Wikipedia title suggestions. Embedded assumptions are stored verbatim as kind `assumption` [C36]. Live gemma4: 16 s, 7 good sub-questions.
  - gather (`atlas/gather.py`): per-kind budgets in `[gather]` (wikipedia 8, wikivoyage 1, references 10, openalex 4, gazetteer 2; max 25; leftover capacity is refilled in the same order).
    - Wikipedia: the hotspot (en + up to 2 local wikis), Wikidata-linked items (P206, P706, P4614, P361, P131) in en, and the model's titles only when the page exists and isn't a disambiguation page [C30]. Cited by `oldid`.
    - References [C31] (`atlas/wiki.py`): an article's external links, ranked by family. Wayback copies are paired with their originals; tool, search and book links are dropped. robots.txt is respected (no fallback to Wayback when disallowed); the Wayback copy is used only when the original is dead. HTML goes through trafilatura, PDFs through pypdf (`atlas/webtext.py`); unreachable hosts are skipped.
    - OpenAlex (`atlas/openalex.py`): abstract always; full text when the license is CC/PD. The key comes from `OPENALEX_API_KEY` via `Http(secret_params=...)`, which keeps it out of cache files and stored URLs.
    - Gazetteers: `config/briefs/*.json` may list Internet Archive ids (year < 1930); only text windows around the place name are kept.
    - Texts are stored in `data/sources/<question>/<hash>.md` with rows in `sources`; one `runs` row per gather.
  - Region brief contract: `config.Brief` (id, title, countries, systems, leads, sources, gazetteers). No briefs exist yet; they are step 10 content.
  - chunk (`atlas/chunk.py`): heading-aware split (~1,200 word-or-punctuation tokens, 150 overlap; reference sections dropped), bge-m3 embeddings, relevance = best cosine against the question + sub-questions + assumptions, keeps ≥ 0.35 and at most 120, best first.

## Moved from the handoff on 2026-12-17 (evening)

- **Kuttanad live run (gold-kuttanad):** extract 120 chunks in 25 min → 265 claims, 49 rejected (most from a PDF in a legacy Malayalam font: such paragraphs are now dropped at fetch); consolidate → 222 groups (78 solid); dossier OK (9 points, 0 dropped refs). Pipeline draft v3 (markers normalised, one retry when a section is short): 543 words, lint 0 errors; verify 17 of 34 sentences supported, 14 open (mostly uncited scene sentences). In the workbench: `drafts/kuttanad.md`, `verify/`.
- **Gold re-digs: done (10:00).** Gather v2 + round-robin fill, all claim groups to the dossier, wider spans. Recall in the dossier: Kuttanad 52%, Salt Lake 38%, Sri Lanka 54% (was 19/15/22%); precision 30/30, 26/30, 26/30 (target 27). Details in `evals/results/README.md`.
- **Public history note:** commit 80eb66a briefly put the Salt Lake draft in `evals/gold/salt-lake/entry.md` (removed in the next commit). Purging it needs a force-push: Piotr's call.

## (archived 2026-12-18) Depth rework (2026-12-17 evening)

Piotr found the Salt Lake gold story shallow (it scores 3 of his 17 review points). Experiments and his decisions are in the Claude Doc "Atlas of Why: depth experiments" https://claude.ai/artifact/L7BXqgCZR2ioZtjfm4YWmG (his comments answered there). Experiment code and outputs: `data/workbench/experiments/2026-12-17-depth/` (`harness.py` = Ollama or `claude -p` call; `calls.jsonl` = every call's time and tokens).

**Piotr's instruction (18:40):** pick the best approach (simpler if similar), implement all changes, create new gold stories and all content, so he only reviews. Keep this handoff updated: the 5-hour limit may cut the session.

**Decisions (Piotr, in the doc):**
- Backend: Claude Code (`claude -p` on his Pro subscription, no API key, extra usage off) for every step it does better; gemma as fallback behind one setting.
- Pipeline must be simple: a checklist the reviewer scores, plus the reader's questions and whether the text answers them. No 8-step design.
- Page shape: four sections (~1,100 words) + collapsible "Questions readers ask" (6–8 cited answers) + "Open questions" box ("We couldn't find a published source for these" + "Know a source? Send it" mailto atlasofwhyhq@gmail.com) + a site-wide promise ("Every sentence is sourced. Where sources run out, we say so.") + a "Help us answer" page listing all open questions. Agreed.
- Science notes: one reusable note per mechanism ("Why sewage ponds don't smell"), linked inline, opens in a `<dialog>`; own sources; grow as stories need them. Agreed.
- Rewrite all three gold stories with the new pipeline; Piotr reviews those, not the old copies.
- Season 1 = countries PK, IN, BD, LK, MV, MM, TH + MY, rivers counted by country, halves only a label (Thailand's Pacific side joins). Change `config/seasons/s01.yaml`, rerun shortlist.
- Regenerate the question cards with Claude (incl. new regions), then Piotr triages.

**Results that chose the design (Salt Lake, judged against Piotr's 17 points by Sonnet):** gold 3; gemma drafts 5–7; Opus from the old dig + 2 web research rounds 14 (`out/final/opus_final2.md`). One Opus research call from scratch (`prompts/research_full.md`, web tools + `fetch_text.py` to read pages): 107 claims, all 107 quotes found by `atlas/quotes.py`, gold recall 34/61 = 56% (the local dig: 38%), 7 min. Opus draft from that research alone: 11/17, 8 NEEDs. Sonnet review (`prompts/review_simple.md`: 8-item checklist K1–K8 + reader questions answered yes/partly/no): 2/8 pass, 19 open high/medium questions. Gap research on 14 of them (Opus, `prompts/research_r2.md`): running at 18:40 → `out/simple/gap1.json`; then `check_quotes.py`, `simple_redraft.py`, judge.

**Gap round result (19:55):** 39 more claims, all quotes found, 9 min; redraft 11/17 (no gain; checklist 1/8, the free reviewer again found ~20 open questions). Judge repeatable (opus_final2 re-judged 13.5). opus_final2's lead is P9/P10, facts only Piotr's hand-researched gold set held; on the other 15 points: 12 vs 11.

**Chosen pipeline (similar quality → the simpler):** `atlas story Q` = research (Opus + web, one call; code checks every quote; claims load as claim groups `r001…`) → draft v4 (Opus; four sections + Questions readers ask + open_questions) → lint → review report for Piotr (Sonnet: checklist K1–K8 + reader questions; no loop) → verify (Sonnet, all sentences in one call). About 10 min per story. The local dig + gemma stay as `backend = "ollama"`.

**Build list:** [x] backend `[models] backend` + `ClaudeCode` client (737e227) · [x] `atlas research` (web research, quotes checked, claims replace the question's dig claims as r001…) · [x] draft v4 (questions, open_questions; no gold example) · [x] `atlas review` (checklist + reader questions → `workbench/reviews/`) · [x] verify in one Claude call · [x] lint for the new sections · [x] `atlas story Q [--slug S --take-over-draft]` runs research → draft → notes → lint → review → verify (ed89fa4) · [x] site: folded questions, open questions box + send-a-source mailto, promise, `/open-questions/` (858d00f) · [x] Season 1: Chao Phraya + Mekong (Thailand) systems, halves a label only, briefs (pushed; discovery-refresh run 50130660032 for TH places, then `atlas sync`, `atlas season s01`, `atlas questions s01`) · [x] cards: gemma cards count as stale under Claude; cards on Sonnet (1504cf2) · [x] science notes: `atlas notes SLUG`, notes are entries `note-<slug>` in `workbench/notes/`, story links `[words](note:slug)`, site panel + `/notes/<slug>/` (101bcf3) · [ ] gold stories run: the 2026-12-17 run hit the usage limit at 20:05 (only Salt Lake research + draft); rerun 2026-12-18 09:22 as one chain (`data/logs/gold-stories-v3.log`): 3 stories → `atlas sync` → `atlas season s01` → `atlas questions s01`. Salt Lake done 09:24 (2 notes, review 0/8, 24 reader questions, verify 68/92 supported); Kuttanad 09:37 (2 notes, review 1/8, verify 59/120: 36 of 37 unsupported sentences had no marker, the drafter grouped 2–3 sentences under one); Sri Lanka 09:48 (3 notes, review 2/8, verify 71/119). Fix 5d12f93: `draft.carry_markers` gives an uncited sentence the next marker in its paragraph; applied by hand to all three drafts (copies before: scratchpad), **re-run `atlas verify <slug>` for all three once the chain frees the DB** · [ ] regenerate cards (in the same chain) · [x] design: canvas https://claude.ai/artifact/KDF5uYynq346eLm9cATqL6 (round 2 merged page, Delta chosen; site restyled 1e8fb7c) · [ ] explainer doc + findings doc reply (thread 42290d49) + handoff tidy.

Assumption for Piotr's veto: Season 1 takes Thailand's Chao Phraya and Mekong places only inside Thailand; Mekong places in Laos, Cambodia, Vietnam stay in Season 2.



## (archived 2026-12-18) Build order (Piotr's decision, updated 2026-12-16)

Track 1 code: all Claude's. Track 2 content: Claude researches and drafts; Piotr reviews and approves. Track 3 Piotr: review, triage, step 28.



## (archived 2026-12-18) Step checklist

| Step | What | Status |
|---|---|---|
| 0–2, 4, 11, 13, 14, 16, 20, 21 | foundations, site, data platform, heartbeat, advice, gather | done |
| 3, 5 | Gold #1 Salt Lake: research + draft | claims + draft done; publish waits for Piotr |
| 6, 8, 12 | ERA5, climate dbt, GloFAS + pulse dbt | done (live on the data branch) |
| 7 | Gold #2 Kuttanad | claims + draft done |
| 9 | Gold #3 Sri Lanka tanks | claims + draft done |
| 10 | Judgment pack | done (place kinds, briefs, style guide v2); prompt tuning follows the evals |
| 15 | Source watch | done |
| 17 | Discovery | done; full run in progress |
| 18 | Season shortlist + questions | code done; run after discovery |
| 19 | Triage page | done |
| 22, 23 | Extract, consolidate | done (live on Kuttanad) |
| 24 | Dossier, twins, evals | done; recall and precision under target |
| 25, 26 | Draft + lint, verify | done |
| 27 | Approve + publish | done (dry run only until Piotr approves) |
| 28 | Ship 7 pipeline entries | Piotr |



## (archived 2026-12-18) Current state

- **Every code step is built**, evals included (`atlas eval recall|precision|sensitivity|runtime --slug S`). Tests: 192 pytest + dbt CI build green. `scratchpad check.sh` runs ruff, pytest and the dbt CI build: CI broke once because only pytest ran locally.
- **Tasks 1–3 (ERA5, climate dbt, GloFAS + pulse dbt): done** (`atlas/sources/{era5,glofas,rows}.py`, `dbt/models/*/stg_era5_daily…mart_entry_pulse`). entry-assets run 49907826361 backfilled all 3 points; ERA5 recent data reaches back 400 days (`SEASON_DAYS`) so season-to-date facts exist. Facts live: Salt Lake 1,620 mm/yr, July wettest; Kuttanad 2,900 mm, June; Sri Lanka 1,190 mm, November.
- **Task 4 (source watch): done.** `atlas/sourcewatch.py`, `atlas-data source-watch`, `source-watch.yml` (Mon 01:17), marts `mart_source_status`, `mart_entry_verified`; one "Re-verify: <slug>" issue per entry; `atlas sync` marks entries re-verify. Site shows the last-verified date from the mart.
- **Task 5 (discovery): done.** `atlas/discovery.py` (QLever first, WDQS fallback; MediaWiki API by POST), `discovery-refresh.yml` (matrix per country, merge job: `hotspots-place` → dbt `+mart_hotspots` → publish). Fixed on 2026-12-16: places abroad or at longitude 0 (kind `out_of_area`), places listed under two countries (one row per qid, as `stg_hotspots`), and the nearest-sea lookup (10× faster). **Run 49928067062 published 49,827 places**; issue #7 closed itself.
- **Step 18 (season + questions): done (v2, 2026-12-17 08:10).** First run (prompt v1, 02:03): 810 cards; ~25 of the top 100 concrete puzzles; Indian states, a time zone and the Supreme Court were hotspots (place kinds lacked India and Sri Lanka). Re-run after place kinds v2 + questions prompt v2: shortlist of 300 without provinces (settlement 201, admin_area 31, heritage 23, protected_area 13, other 5); **339 cards** (+3 gold), 70% Ganges–Brahmaputra; about half concrete puzzles (Brahmaputra's 1897 shift, Sreemangal's 520 mm day without floods, Taunggyi on ridges, Hulhumalé pumped from the sea floor, Attock's Bengal boat builders). Still common: "How did river X help Y become a capital/hub" templates; a few off theme (Tagore's university, Humayun's tomb garden). Ready for triage (`atlas triage`).
- **Task 9 (triage page): done.** `atlas triage [s01] [--port 8765]` → http://127.0.0.1:8765/. Card view keys: k keep, s skip, l later, n note, u undo; no more than 2 cards in a row from one system; novelty re-rank after every keep. Table view `/table` with country/system/decision/min-score filters and bulk keep/skip/later.
- **Tasks 6–8 + steps 24/25/27 (extract, consolidate, dossier, draft, lint, verify, approve, publish): done.** `atlas dig Q [--until expand|gather|chunk|extract|consolidate|dossier]`, `atlas draft Q`, `atlas lint SLUG`, `atlas verify SLUG`, `atlas approve SLUG`, `atlas publish SLUG --out DIR` (dry run), `atlas entries`. Quotes match by NFKC normalisation + rapidfuzz ≥ 95 + unchanged numbers (`atlas/quotes.py`); rejected claims go to `claim_rejections`. Overrides in `workbench/overrides/<slug>.yaml` (`key: reason`).
- **Evals on the 3 gold questions** (`evals/results/README.md`): see above; verify sensitivity 10/10; runtime 18–52 min (old). Recall also reports `recall_cited` (gold facts in groups the dossier cites: 10–16%).
- **Gold content (track 2):** Salt Lake: 61 claims, 12 sources, 6 conflicts; entry draft 607 words. Kuttanad: 48 claims, 10 sources (English + Malayalam), 3 conflicts; entry draft 621 words. Sri Lanka tanks: 68 claims, 7 sources (English + Sinhala), 5 conflicts; entry 713 words. Claims are built by a check that every quote matches its source text exactly.
- **Gold import (2026-12-17, b043c21):** `atlas gold-import <slug>` loads `evals/gold/<slug>/claims.json` as sources/chunks/claims/claim_groups under question `hand-<slug>` (group ids `hand-<slug>:k02`, so markers `[c:k02]` resolve unchanged) and registers `workbench/gold/<slug>/entry.md` as entry `<slug>`. Idempotent; refuses to replace an approved/published entry of another question. All three imported; `kuttanad`'s pipeline draft row was replaced (file stays in `drafts/`). A pipeline draft whose default slug belongs to another question now falls back to the question id (`drafts/gold-kuttanad.md`). Lint: kuttanad and salt-lake 0/0; sri-lanka-tanks 1 error: title names Anuradhapura, not the point's name Tissa Wewa (Piotr's call: retitle or accept). Earlier "lint clean" notes for the gold drafts had used other place names.


## (archived 2026-12-18) Icebox (commercial ideas, 2026-12-13; nothing scheduled)

- Measure demand (email list + cookie-free counter: accounts, ask first). Go/no-go 12 months after v1: ≥ 1,000 subscribers → grants, book, paid tier.
- Audience: armchair readers, planners, teachers. Distribution: r/geography, r/MapPorn, HN. Grants once 10+ entries are live.
- If charging: Open-Meteo free tier is non-commercial → ERA5 from Copernicus; move hosting off Pages.

## (archived 2026-12-19) Handoff as of 2026-12-18 evening: veto list, writing-method and source-finder experiments, v2 pipeline

Last updated: 2026-12-18, 10:35. Claude builds all remaining code (Piotr's tasks 1–9 included), then the content; Piotr approves and edits all content. Read this first; older step detail is in `docs/handoff_archive.md`.

### Decisions of 2026-12-16 (Piotr, before a long time off)

- **All of Piotr's coding tasks are Claude's now.** Piotr stays approver and editor of all content.
- **Gold stories stay drafts** in the private workbench (`data/workbench/gold/<slug>/entry.md`); nothing public, no Wayback saves, until Piotr approves. `evals/gold/<slug>/claims.json` (the truth set: source quotes only) is in the public repo, as the plan says.
- **Text licence: CC BY-NC-SA 4.0.** Code MIT.
- **Pipeline LLM: local Ollama only** (gemma4:26b, bge-m3). No paid API.
- **Open items: Claude decides** and lists them below for Piotr to veto.

### Decisions for Piotr to veto

Piotr 2026-12-17: keep all as listed; tweak later if needed.

1. **Halves labels** (`evals/halves_check.yaml`): kept as proposed; 57/58 pass, Dieng Plateau is a pin on the divide.
2. **Forces** (`config/forces.yaml`): the 20 drafted forces kept unchanged.
3. **Rainy month = normal ≥ 150 mm** kept (Salt Lake Jun–Sep, Kuttanad Apr–Nov); now a dbt var `rainy_month_mm`.
4. **Scope** (`config/scope.yaml`): the 24 countries kept.
5. **"When to see it"**: the rainy-months line moved into `mart_entry_facts` (`climate_rainy_months`, citable by drafts); the site reads it and falls back to its own rule. The river peak line stays site-side for now.
6. **Place kinds** (`config/place_kinds.yaml`, step 10): built from the 150 most frequent P31 classes. Excluded: events, languages, abstract (parallels, borders, ecoregions), organisations, airports, universities, stadiums, out_of_area. `admin_area` (districts, upazilas) is kept, not excluded.
7. **Gold questions** (one per gold story): Salt Lake "Why does Kolkata send its sewage to the fish ponds beyond Salt Lake?"; Kuttanad "Why do farmers in Kuttanad grow rice below sea level?"; Sri Lanka tanks "Why is the dry zone around Anuradhapura dotted with thousands of tanks?" (pin: Tissa Wewa, Q20823336).
8. **Region briefs** (`config/briefs/*.json`): one per Season 1 system, matched by system only (a country match would give Kerala leads to Ganges questions). Gazetteers are public-domain Internet Archive scans whose `_djvu.txt` downloads; Digital Library of India scans were dropped because their text files are named differently.
9. **Style guide v2** (`docs/style_guide.md`), fed to the draft prompt.
10. **Eval matching:** gold claim recall counts a gold claim as found at bge-m3 cosine ≥ 0.75 (`[evals] recall_cosine`). Planted errors for verify_sensitivity stay in the private workbench because they quote the unpublished entry.
11. **Place kinds v2** (2026-12-17): the list now covers the full run (462 classes; `other` 24,668 → 2,401 places). New excluded kind **`province`** (first-level divisions: Indian states, provinces, prefectures, Bangladesh divisions, Malaysian and Myanmar states): their pageviews put them in the top 400 but their cards were the vaguest. Non-places (time zone, ethnic group, civilisation, upper house, supreme court, constituencies) are excluded.
12. **Questions prompt v2:** 1–5 cards (was 3–5), the hook must carry a concrete strange fact, template and off-theme questions are named as non-cards. Untriaged cards from an older prompt or a hotspot that left the shortlist are deleted when `atlas questions` runs; triaged and gold cards never.
13. **Gather ranks linked Wikipedia pages** (graph, expand titles, admin areas, and now the main article's links) by bge-m3 cosine to the question + sub-questions, pages naming the country first.
14. **Press source kind:** WordPress site search (`orderby=relevance`) on Mongabay (global; India for IN) and Groundviews (LK), queries = place + OpenAlex queries, ranked by bge-m3, cosine ≥ 0.5, budget 2 (references 10 → 8). Down To Earth, Dialogue Earth, The Diplomat, India Water Portal answer 403 to bots.

### Writing method (2026-12-18 evening, IN PROGRESS: resume here)

**Piotr's review of copies B–E (evening):** writing is Claude's; gemma may read. All four read as fact lists: too many numbers (worst in the openings), sentences that read as written one by one (B and D "unacceptable, we'd lose readers in the first section"), "source" / "one source says" overused, a reader question repeating what the text answered. Best: his second-listed copy (likely E, gemma + Sonnet strict) "decent, natural, interesting", then C (hybrid). Goal: a gripping read, facts woven in and confirmed, as many as fit.
**Cause found:** the style guide itself (v3) says "one fact per sentence" and "a fact from one small website reads 'one source says'", and the strict writer is sentence-by-sentence JSON.
**Narrative writer test (evening, all on gemma's 295 claims; `run.py` steps `narrative`, `check`, `repair`; prompts `NARRATIVE_RULES`, `REPAIR_*` in run.py):** spine first, open on an act, ≤2 numbers per paragraph, the rest → `figures` tiles, never "sources"/"one source says", ≤1 in 6 unmarked framing sentences, reader questions only for what the body leaves open, style guide passed without the conflicting lines; `draft.carry_markers` before verify (Opus pairs sentences under one marker); verify told glosses and euro conversions are not facts; Sonnet repair makes the smallest fix per flagged sentence.
| copy | writer in / out | supported / partly / unsup. | words (body / all) | reads |
|---|---|---|---|---|
| F `narrative-n-opusc` (round 1) | Opus 30k / 15k | 66 / 20 / 4 of 90 | 2,041 | flows, real paragraphs; "none of the sources…" in answers |
| G `narrative-n-sonnetc` | Sonnet 68k / 12k | 68 / 9 / 3 of 80 | 1,625 | still choppy, near sentence-by-sentence |
| **H `narrative-n2-opus-repaired`** (round 2) | Opus 30k / 15k | 61 / 11 / 0 of 72 before repair | 895 / 1,876 | best so far: flows, few numbers, no "source" talk |
H per story ≈ list $0.70 (Opus writer ~0.45 + Sonnet verify ~0.15 + repair ~0.08) + gemma read 18 min local.
**Piotr (evening): H is "excellent", use it going forward. Built (bedfc9b, pipeline v5):** `atlas story` = plan (Sonnet, `atlas/plan.py`, `prompts/plan.md`) → research (still Opus `atlas research` until the finder test decides) → `draft.write_story` (`prompts/narrative.md`, figures + spine in frontmatter) → notes → lint → review (K9 "reads as a story" added) → verify (`verify_batch` v2: glosses and euro conversions are not facts) → `atlas/repair.py` (Sonnet, smallest fix per flagged sentence) → verify again only for changed sentences (`verify(reuse=…)`). Migration 003: `claim_groups.answers` (plan question ids). Style guide v4. Entry word ranges in settings updated (opening 80–130, sections 200–320/200–320/120–220).
**Source-finder test (done; logs `data/logs/sources-{read,write}.log`; `data/workbench/experiments/2026-12-18-sources/exp.py`, log `data/logs/sources-read.log`, DB copy in scratchpad 021798116373):** Kuttanad and Sri Lanka tanks; finders: opus (yesterday's Opus research URLs, 23/20 pages), sonnet (WebSearch-only call, 16/15 URLs, ~32k/17k in, ~$0.1), local (free gather: Wikipedia, OpenAlex, press, gazetteers, brief leads; 25/25), sonnet+local, all. Gemma reads every page once; `score` = gold recall (evals/gold claims, cosine ≥ 0.75) + plan question coverage per set; then `write <set>` (Opus narrative + verify + repair) only for the winners. Then: build the winning finder into `atlas story` and tell Piotr.

| set | Kuttanad pages / claims / gold recall | Sri Lanka pages / claims / gold recall |
|---|---|---|
| opus | 23 / 288 / 23 of 48 | 20 / 495 / 43 of 68 |
| sonnet | 16 / 164 / 26 (q5 thin) | 15 / 482 / 38 (q10 thin) |
| local (free) | 25 / 312 / 24 (q22 thin) | 25 / 342 / 39 |
| sonnet+local | 38 / 410 / 28 | 39 / 709 / 44 |
| all | 54 / 576 / 29 | 52 / 854 / 45 |

Every set covers every plan question. Gemma read ~50 s/page.

**Written (Opus narrative + Sonnet verify + repair) for `local` and `sonnet+local`, both stories:** supported 67/71 (Kuttanad), 87/74 (Sri Lanka) of 84–100 sentences before repair; 1–3 unsupported each. Prose is at Salt Lake H level in all four; sonnet+local adds depth in Kuttanad (sinking land, who pays, other crops). **Verdict: finder = Sonnet WebSearch leads + free local gather, gemma reads (~$0.10 + ~30 min local); the Opus finder is not needed (lower recall than sonnet+local in both).** Weak point found: **repair**. Every awkward sentence in the four copies came from it (rewrites that repeat a neighbour, source wording such as "water management that controls supplies", a narrative link dropped so a sentence turns garbled). The verifier also flags harmless links ("so", "wooden"). Fixed in code (098c6bd): bold question kept, a rewrite repeating existing text becomes a delete. **Repair v3 test (`exp.py … repair3-sonnet,repair3-opus <set>`, prompt `REPAIR3_*` in exp.py: keep the sentence's job, no source wording, never repeat a neighbour):** same flags, both models, changed sentences re-verified. Supported after re-check: Sonnet 33, Opus 31; still partly 12 / 14 (of 48 flagged). Sonnet still copied the next sentence twice (Kuttanad questions) despite the rule and kept a garbled monsoon sentence; Opus never repeated, kept the story's links ("does little for the dry zone"), answered questions directly, but hedged 2× with "Most likely" on factual sentences (both flagged partly). Opus repair ≈ $0.22 vs Sonnet ≈ $0.10 per article. **Recommendation: Opus repair with v3 prompt, "most likely" only for pure framing; one more repair round for sentences still partly after re-check.** Next: on Piotr's go, wire finder + Opus repair v3 into `atlas story`.


Piotr (10:20): produce Salt Lake with a new, token-lighter method and compare it with the v2 copy in detail (pros/cons table) so he can choose; open to a hybrid. He accepts ~10–20% unconfirmed "most likely" sentences if the story is more engaging: engagement is the key. He reviews all copies later. He is short on credits: save findings here as they land.

- **Measured tokens per step (runs table, v2 Salt Lake):** research (Opus + web) 2.87M input (mostly re-read context; Kuttanad 1.31M, Sri Lanka 1.59M), 53k output, 10.6 min; draft 13k in / 8k out; notes 72k in / 6k out (own web research); review 6k / 3k; verify 22k / 8k. **Research is ~95% of input and ~65% of output**: savings must come from research, not from the writer or verify.
- **Experiment:** `data/workbench/experiments/2026-12-18-method/run.py` (reads a copy of the DB; writes `out/`; every call's tokens in `out/calls.jsonl`; log `data/logs/method-experiment.log`). Steps: plan (Sonnet: section whys + 12 reader questions + glosses; done, 2k in / 1.6k out, 13 s) → lean research (Opus; reads pages only with fetch + terms, parallel reads, ≤2 searches per question, claims tagged with question ids, `not_found` list) → two writers from the same facts: **hybrid** (free prose, ~1 in 6 sentences may be unmarked framing or "most likely" reading, never with a number/name) and **strict** (sentence-by-sentence JSON, code adds markers) → checks: code flags numbers missing from cited claims; Sonnet verify on flagged sentences only, plus a full verify for comparison. Outputs: `out/salt-lake-hybrid.md`, `out/salt-lake-strict.md`, `out/check-summary.json`.
- **Lean research result (10:31):** 589k input / 25k output tokens, 4.4 min (v2: 2.87M / 53k, 10.6 min: −79% input, −52% output). 70 claims, all quotes found, from 10 sources (v2: 113 from 23: fewer, so less source variety). Every planned question has claims; only q12 (could other cities copy this?) marked not found.
- **Experiment finished 10:37 (all calls in `out/calls.jsonl`).** Writers: hybrid 17k in / 18k out, 2.5 min, 2,078 words; strict 17k / 22k, 2.9 min, 1,988 words (v2 draft: 2,095). Full Sonnet verify (~22k in / 6–9k out): **strict 90/98 supported, 4 partly, 4 no claim; hybrid 66/105 supported, 21 unsupported, 9 partly, 9 no claim** (30 uncited sentences, 18 flagged by the number check); v2 68/92. Strict is the most accurate copy so far; hybrid reads a little livelier but its unsupported share (20%) is above Piotr's 10–20% "most likely" budget because the unsupported ones are factual, not framing. Token totals per story: v2 ≈ 3.0M in / 78k out; lean research + strict + full verify ≈ 0.63M in / 50k out. Caveat: `prompt_tokens` include cache reads (the bulk of research input), which weigh less in usage limits than fresh tokens.
- **Chain of 10:20 ended 10:44:** `atlas questions s01` done (**606 cards**, Sonnet); `atlas verify salt-lake` done; kuttanad + sri-lanka-tanks verify hit the session limit: rerun both.
- **Gemma-reads test (2026-12-18 afternoon; Piotr: hundreds of pages a month needed).** `gemma_read.py`: gemma4:26b reads the same 10 pages Opus used (35 chunks of 7k chars, 18 min, local): **295 claims, 295/296 quotes verified**, every question covered (Opus 70 claims; 48 of them matched by cosine ≥ 0.75, the rest are Opus multi-quote syntheses or past the 80k-char page cap). `compare_reads.py` does the matching. Then the same strict writer on gemma's claims (`KEPT=out/gemma/kept.json TAG=… WRITER=opus|sonnet CHECK=… run.py <copy db> strict,check`; copy DB in scratchpad 565547628620).

| copy | Claude in / out | ≈ list $ | supported (full verify) | words | reads |
|---|---|---|---|---|---|
| A v2 (`atlas story`) | 2.98M / 78k | ~4.7 | 68/92 | 2,095 | lively, some unsourced |
| B Opus lean research + Opus strict | 0.63M / 54k | ~2.1 | 90/98, 0 unsup. | 1,988 | clear, plain |
| C Opus lean research + Opus hybrid | 0.63M / 54k | ~2.1 | 66/105, 21 unsup. | 2,078 | liveliest |
| D gemma reads + Opus strict | 58k / 39k | ~1.0 | 88/101, 0 unsup. | 2,039 | clear, plain; 2× "sources differ" |
| E gemma reads + Sonnet strict | 53k / 21k | ~0.45 | 81/91, 0 unsup. | 1,776 | hedgier ("One source says" ×4) |

$ = list-price equivalent from `claude -p` `total_cost_usd` of similar calls (research 1.46M/40k = $2.19; Opus writer 19k/18k = $0.51), a proxy for subscription usage; cache reads weigh ~0.1×, so raw input counts overstate the research share. Flagged-only verify instead of full saves ~$0.12 more. Not yet tested: **finding sources without Opus** (D/E used Opus's 10 URLs), and **engagement**: none of B/D/E is yet a gripping feature; that is a writer-prompt change (scene or person opening, a range is just a range, no "one source says" unless sources contradict) at no extra cost per story.
- **Next (after the narrative test):** (1) cheap source finding: Sonnet WebSearch-only call returning 12–15 URLs (no page reading) and/or the local gather (Wikipedia, OpenAlex, press), compared with Opus's 10; (2) engagement rules in the strict writer, Opus vs Sonnet, Piotr picks by reading; (3) rerun `atlas verify` kuttanad + sri-lanka-tanks.
- Piotr's rules from the design review, also for prompts/style guide: a range across sources is just a range ("800 to 1,000"), "sources disagree" only for real contradictions; never tell readers anything was "matched by code".

**Design: Delta (green) chosen** (Piotr 10:20). His one comment (science note looked better in the right column) applied on the canvas. **Site restyled (1e8fb7c):** dark contour hero, tabs, optional key-figure tiles (`figures`), right rail (science-note cards with optional `diagram` rows, sourcing card, map), note opens in a right-hand drawer, open-questions card with "Send a source" buttons; fonts via fontsource; build drops the Opening heading and folds each reader question. Still to do on the site: inline "No source yet" boxes (needs a marker from the drafter), photo picking (Wikimedia), `figures` from the drafter.


### Next step

0. **Piotr reviews the v2 gold stories** (made by `atlas story`, 2026-12-17 evening): `data/workbench/drafts/<slug>.md` for salt-lake, kuttanad, sri-lanka-tanks, each next to `data/workbench/reviews/<slug>-<hash>.md` (checklist + questions a reader still has), `data/workbench/verify/<slug>-<hash>.md`, and its science notes in `data/workbench/notes/`. The old hand-written versions stay in `data/workbench/gold/<slug>/entry.md` (their entries now point at the drafts; `atlas gold-import <slug>` would switch back). He edits files directly; questions as `<!-- Piotr: ... -->`. Then `atlas lint` + `atlas verify` (one call), overrides or fixes, `atlas approve` each note and story, ask before `atlas publish <slug>` (it publishes the story's linked notes with it).
1. **Piotr triages the regenerated cards** (`atlas triage`), written by Sonnet for the new Season 1 shortlist (Thailand's Chao Phraya and Mekong included).
2. Then `atlas story <question>` for each kept card (about 10–15 min each on Claude; a full usage window stops it cleanly, rerun the same command later).
3. Piotr's call, still open: purge commit 80eb66a (briefly held the Salt Lake draft) from public history with a force-push, or leave it.
4. Open (old pipeline, now the fallback only): dig recall gap in gather, draft recall, precision 26/30. Low priority while Claude does the research.

### Piotr's one-time setup (still open)

- **healthchecks.io: done 2026-12-17.** 4 checks (cron in UTC, 1-day grace), each workflow run once and green.
- **Slack: done 2026-12-17** (Piotr: native Mac notifications; reverses [C14]). App "Atlas of Why" with an incoming webhook to `#ntf` as Actions secret `APPRISE_URLS`; healthchecks.io's Slack integration posts to `#ntf` too. Heartbeat dispatched 09:48: green, comment on #4. Alerts only for now (Piotr declined the mission-control extras).
- Done 2026-12-17: project email atlasofwhyhq@gmail.com (site `correctionsEmail`, e384be1); issue #4 pinned.
- Review the gold drafts in the workbench (Piotr will do it once the code work is finished).

### Plan changes (not yet in the plan text)

- Text licence CC BY-NC-SA 4.0. Gold entry drafts live in the workbench, not `evals/gold/`.
- Alerts go to Slack `#ntf` (Apprise `APPRISE_URLS`), not ntfy or a phone; healthchecks.io alerts there too.
- River points set by hand, must pass the 3× HydroRIVERS ratio [C40]. GloFAS from 1997 (climatology 1997–2021).
- ERA5 recent window 400 days (season-to-date needs up to 12 months back).
- `entry-assets` caps new points per run (4). SPARQL: QLever first. Wikipedia cited by `oldid`.
- Discovery: Wikidata places with coordinates outside HydroBASINS and > 20 km from the sea are `out_of_area`.
- Legacy-font PDF paragraphs (> 15% Latin-1 symbols) are dropped at fetch.
- Dossier runtime borderline (extract alone 25 min for 120 chunks); levers: chunk cap ~90, MTP variant.

### Facts a new session needs

- Done code steps (tasks 1–9, discovery, triage, evals, gold import) and the old step checklist: `docs/handoff_archive.md`. Tests: 192 pytest + dbt CI build; `scratchpad check.sh`-style: ruff, pytest, dbt CI build before pushing.
- Laptop CLI: `uv run python -m atlas <cmd>` (Mac quirk). `atlas-data` locally: `uv run python -c "import sys; from atlas.data_cli import app; sys.argv=['atlas-data', ...]; app()"`.
- The local DuckDB is locked while a pipeline command runs; read it with `duckdb.connect(path, read_only=True)` only when nothing writes.
- Don't commit code or config changes a running chain will reach: steps import their modules lazily while settings stay cached from process start (2026-12-17: Salt Lake's dossier step died with `KeyError: dossier_max_groups`).
- Logs of long runs: `data/logs/`. Start long runs with `nohup caffeinate -i …` (the hold ends with the run; see CLAUDE.md).
- Site preview with data: see `docs/handoff_archive.md` (Step 2/11 detail). `npx astro check` in `site/` (Node 24 via asdf), `ASTRO_TELEMETRY_DISABLED=1`.
- Laptop: M4 Air 32 GB; Ollama models gemma4:26b, bge-m3, qwen3-embedding:0.6b. `OPENALEX_API_KEY` in `~/.zshrc` (never read or print it).
- Human-readable explainer for Piotr (how everything works, choices, science, status): Claude Doc https://claude.ai/artifact/8VywQDtyhdqzpfLf5Poy6a (2026-12-17); keep it in step when the architecture or the numbers change.
- Plan master: Claude Doc https://claude.ai/artifact/11Cqh3EmNgzPRTfVoC5Epw, mirrored in `docs/plan.md`.
- 4-week unattended clock 2026-12-12 → 2027-01-09 (heartbeat comments on issue #4).

