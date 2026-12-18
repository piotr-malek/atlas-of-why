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

