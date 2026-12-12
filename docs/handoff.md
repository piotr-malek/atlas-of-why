# Handoff

Last updated: 2026-12-12, step 16 built; first heartbeat run next. Read this first; it is enough to resume without reading the code.

## Current state

- **Phase 0 (assumption checks): done.** All 15 pass, most with a small plan change. A9: gemma4:26b fits (17 GB, no swap) but the estimated dossier time is 47 min vs the 45-min target; step 4 benchmarks the MTP variant. Details: `docs/assumptions.md`, `docs/models.md`.
- **Step 1 (repo skeleton): done.** Public repo `piotr-malek/atlas-of-why`, private workbench `piotr-malek/atlas-of-why-workbench` cloned into `data/workbench/`. CI (ruff, pytest, `atlas check-config`) green on the first push.
- **Step 2 (site shell): done.** Live at https://piotr-malek.github.io/atlas-of-why/ (Astro 7.5 in `site/`, deployed by `build-site.yml` on pushes touching `site/**` or `config/**`). Story schema in `site/src/content.config.ts`; entry layout `site/src/pages/stories/[slug].astro`; MapLibre + OpenFreeMap load only on tap (`LazyMap.astro`, CSS injected on tap). One placeholder entry, `layout-sample` (noindex, out of RSS and sitemap). Lighthouse mobile: performance/accessibility/best practices 100 on home and entry, 5 KiB before the map.
- **Step 4 (laptop core): done.** `atlas init` (idempotent migrations + reference data from config), `atlas status` (tables, runs per step, stale outputs), `atlas smoke` (live gemma4:26b JSON answer + bge-m3 embedding, logged in `runs`; second call served from the run log). Modules: `db.py`, `migrations/001_initial.sql`, `http.py` (UA, per-host rate limit, retries + Retry-After, base64 disk cache), `runs.py` (`run_once` keyed on step + entity + input hash + prompt version + model), `llm.py` (versioned prompt files, Ollama `/api/chat` with JSON-schema `format`, one retry on invalid JSON), `embed.py`. 30 tests. On the laptop run the CLI as `uv run python -m atlas …` (see CLAUDE.md Mac quirk). Deferred: embedding model choice (needs gold sources, track 2) and the MTP benchmark (only if dossiers are too slow).
- Ollama facts: the native API honours `num_ctx` on the MLX runner (checked with `ollama ps`); the MTP variant is not installed, benchmark it only if dossiers are too slow.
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

- **Step 20 (travel advice): done.**
  - `atlas/advice.py`: GOV.UK content API (`/api/content/foreign-travel-advice/<slug>`); `config/scope.yaml` `govuk_slug` where the slug isn't the country name (MO → `macao`). Stores alert_status, the "Areas where FCDO advises against travel" summary and the URL in the `advice` table.
  - `advice.effect(con, slug, country, now)` → go_with_locals, travel_nudges, reason, stale (> 90 days, `STALE_DAYS`). Whole-country warning blocks; none allows; parts needs an ok/avoid decision per entry (with the quoted advice text), which lapses when the advice fingerprint changes. Cards (step 18/19) and publish (step 27) call it.
  - CLI: `atlas advice COUNTRY`, `--all`, `--status`, `--entry SLUG --decision ok|avoid --quote "..."`. `atlas status` lists countries with advice older than 90 days or never fetched.
  - Live run 2026-12-12, all 24 countries: "parts" for PK, IN, BD, MM, TH, LA, KH, MY, PH; the rest none.

- **Step 21 (expand, gather, chunk): code done; live check on Kuttanad in progress.**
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

## Next step

1. Finish the step 21 live check: `uv run python -m atlas dig gold-kuttanad` (gather, then chunk); look at the source mix and the kept-chunk count, and tune `[gather]` if references are thin. Then Claude's halves of 8, 12, 15, 17, 19, 22, 23, 26, built against fixtures. Track 2 content after.
2. Glance at the 4-week clock each Monday's heartbeat comment; it ends 2027-01-09.
3. Piotr's one-time setup (plan section 12): pin the "Weekly heartbeat" issue; add the Actions secrets `NTFY_TOPIC` (any hard-to-guess topic name; subscribe in the ntfy app), and `HC_HEARTBEAT`, `HC_WEEKLY_REFRESH`, `HC_SEEN_FROM_SPACE` (healthchecks.io ping URLs: weekly checks, grace about 1 day). Task 1 (issue #3); confirm the halves labels.

## Build order (Piotr's decision)

Track 1, Claude's code: steps 1, 2, 4, 6, 11, 13, 14, 16, 18, 20, 21, 24, 25, 27, and Claude's half of 8, 12, 15, 17, 19, 22, 23, 26 (contracts, fixtures, failing tests, hint ladders, plumbing).
Track 2, Claude's content: steps 3, 5, 7, 9 (gold stories: Salt Lake, Kuttanad, Sri Lanka tanks), 10 (region briefs, style guide v2, place kinds, prompts, halves labels).
Track 3, Piotr: review content; his tasks 1–9; triage; step 28.

## Step checklist

| Step | What | Owner | Status |
|---|---|---|---|
| 0 | Phase 0 assumption checks | Claude | done (15/15, see assumptions.md) |
| 1 | Repo skeleton | Claude | done |
| 2 | Site shell | Claude | done (live on Pages) |
| 3 | Gold #1 Salt Lake research | Claude (track 2) | — |
| 4 | Laptop core (db, http, llm, embed, status) | Claude | done |
| 5 | Gold #1 write + minimal publish | Claude; Piotr reviews | — |
| 6 | Data branch, `atlas-data publish`, dbt skeleton; task 1 ERA5 extractor | Claude + Piotr | Claude's half done; task 1 open (#3) |
| 7 | Gold #2 Kuttanad | Claude (track 2) | — |
| 8 | Task 2 climate dbt; climate panel | Piotr + Claude | — |
| 9 | Gold #3 Sri Lanka tanks | Claude (track 2) | — |
| 10 | Judgment pack | Claude (track 2) | — |
| 11 | Seen from space | Claude | done except the gold-entry check (needs track 2 entries) |
| 12 | Task 3 river pulse; river SVG, ratio test | Piotr + Claude | — |
| 13 | Static hydrography + halves | Claude | done (hydro-v1 published; 98% halves_check) |
| 14 | Water seasonality | Claude | done |
| 15 | Task 4 source watch; workflow, issues | Piotr + Claude | — |
| 16 | Heartbeat, ntfy, healthchecks.io, start 4-week clock | Claude | done; clock 2026-12-12 → 2027-01-09; secrets are Piotr's setup |
| 17 | Task 5 discovery; matrix workflow | Piotr + Claude | — |
| 18 | Season shortlist + questions | Claude | — |
| 19 | Task 9 triage page (FastAPI) | Piotr; Claude supplies contract/tests | — |
| 20 | Travel advice | Claude | done |
| 21 | Expand, gather, chunk | Claude | code done; live check in progress |
| 22 | Task 6 extract | Piotr + Claude | — |
| 23 | Task 7 consolidate | Piotr + Claude | — |
| 24 | Dossier, twins, evals | Claude | — |
| 25 | Draft + lint | Claude | — |
| 26 | Task 8 verify | Piotr + Claude | — |
| 27 | Approve + full publish | Claude | — |
| 28 | Ship 7 pipeline entries | Piotr | — |

## Plan changes from Phase 0 (not yet in the plan text)

- River points are set by hand and must pass the 3× HydroRIVERS ratio before the river panel shows (GloFAS put the Hooghly ~5 km west of its channel).
- `entry-assets` caps new points per run (`open_meteo.max_new_points_per_run = 4`): ~1,800 Open-Meteo calls per new point.
- SPARQL: QLever (`qlever.dev`) first, WDQS as fallback; backoff on 429.
- Travel advice: `alert_status` is country-level; `to_parts` statuses need a per-entry `advice_ok` / `advice_avoid` decision shown from the advice text.
- dbt unit tests take `ref('stg_...')` inputs, not Parquet sources.
- Wikipedia sources are cited by `oldid` permalink; Wayback saves only for other sources, failures logged.
- `atlas-data publish` retries 8 times with jitter.
- `weekly-refresh` also backfills new points left over by the per-run cap.
- Satellite reads run only in Actions (2 s/point there, minutes from the laptop).
- Dossier runtime is borderline (47 min est.); levers: MTP variant, chunk cap ~90.

## Open questions for Piotr

- Confirm the 58 halves labels in `evals/halves_check.yaml` (Dieng Plateau is the one miss; its pin sits on the divide).

- Review `config/forces.yaml`: 20 forces drafted by Claude (the brief's list was never saved). Rename, merge or add freely.
- Review `config/scope.yaml`: 24 core countries (South, Southeast, East Asia incl. HK, MO); out: Central Asia and Mongolia (northern season), Afghanistan and North Korea.

## Facts a new session needs

- Local folder: `~/Documents/Code/projects/atlas_of_why`, its own git repo (remote `piotr-malek/atlas-of-why`) inside Piotr's projects workspace, which is a different repo. The Phase 0 test repo `atlas-phase0-test` was deleted after A11/A12.
- Laptop: M4 Air, 32 GB, macOS; `uv` 0.13.7, Python 3.13.7, `gh` logged in as piotr-malek, Ollama installed. Models pulled: gemma4:26b, bge-m3, qwen3-embedding:0.6b.
- `OPENALEX_API_KEY` is set in `~/.zshrc` (never read or print it).
- Plan master: Claude Doc https://claude.ai/artifact/11Cqh3EmNgzPRTfVoC5Epw, mirrored in `docs/plan.md`.
- Project email and ntfy/healthchecks.io accounts: not created yet (Piotr's one-time setup, needed by step 16). Until the email exists, "Suggest a correction" links to a GitHub issue; set `correctionsEmail` in `site/src/site.ts` when it does.
- Node 24.24.0 via asdf, pinned in `.tool-versions` (Astro 7.5 needs ≥ 22.23.4). Site commands run in `site/`: `npm ci`, `npx astro check`, `npm run build`. Set `ASTRO_TELEMETRY_DISABLED=1`.
