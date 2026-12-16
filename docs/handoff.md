# Handoff

Last updated: 2026-12-16, Piotr's handover: Claude now builds all remaining code (tasks 1–9 included), then the content. Read this first; it is enough to resume without reading the code.

## Decisions of 2026-12-16 (Piotr, before a long time off)

- **All of Piotr's coding tasks are Claude's now** (tasks 1–9: extractors, dbt, extract, consolidate, verify, triage page). Piotr stays approver and editor of all content.
- **Gold stories stay drafts** in the workbench; nothing goes public, no Wayback saves, until Piotr approves.
- **Text licence: CC BY-NC-SA 4.0** (the project may carry ads one day; NC can be loosened later, never tightened). Code stays MIT.
- **Pipeline LLM: local Ollama only.** No paid Claude API. A `claude -p` (subscription) backend may be added, off by default. Long overnight Ollama runs are approved (caffeinate).
- **Open handoff items: Claude decides** and lists each decision under "Decisions for Piotr to veto".

## Current state

- **Phase 0 (assumption checks): done.** All 15 pass, most with a small plan change. A9: gemma4:26b fits (17 GB, no swap) but the estimated dossier time is 47 min vs the 45-min target; step 4 benchmarks the MTP variant. Details: `docs/assumptions.md`, `docs/models.md`.
- **Step 1 (repo skeleton): done.** Public repo `piotr-malek/atlas-of-why`, private workbench `piotr-malek/atlas-of-why-workbench` cloned into `data/workbench/`. CI (ruff, pytest, `atlas check-config`) green on the first push.
- **Step 2 (site shell): done.** Live at https://piotr-malek.github.io/atlas-of-why/ (Astro 7.5 in `site/`, deployed by `build-site.yml` on pushes touching `site/**` or `config/**`). Story schema in `site/src/content.config.ts`; entry layout `site/src/pages/stories/[slug].astro`; MapLibre + OpenFreeMap load only on tap (`LazyMap.astro`, CSS injected on tap). One placeholder entry, `layout-sample` (noindex, out of RSS and sitemap). Lighthouse mobile: performance/accessibility/best practices 100 on home and entry, 5 KiB before the map.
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

## Next step

1. Claude's halves of 15, 17, 19, 22, 23, 26, built against fixtures (then steps 18, 24, 25, 27 of track 1). Track 2 content after.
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
| 8 | Task 2 climate dbt; climate panel | Piotr + Claude | Claude's half done; task 2 open (#5) |
| 9 | Gold #3 Sri Lanka tanks | Claude (track 2) | — |
| 10 | Judgment pack | Claude (track 2) | — |
| 11 | Seen from space | Claude | done except the gold-entry check (needs track 2 entries) |
| 12 | Task 3 river pulse; river SVG, ratio test | Piotr + Claude | Claude's half done; task 3 open (#6) |
| 13 | Static hydrography + halves | Claude | done (hydro-v1 published; 98% halves_check) |
| 14 | Water seasonality | Claude | done |
| 15 | Task 4 source watch; workflow, issues | Piotr + Claude | — |
| 16 | Heartbeat, ntfy, healthchecks.io, start 4-week clock | Claude | done; clock 2026-12-12 → 2027-01-09; secrets are Piotr's setup |
| 17 | Task 5 discovery; matrix workflow | Piotr + Claude | — |
| 18 | Season shortlist + questions | Claude | — |
| 19 | Task 9 triage page (FastAPI) | Piotr; Claude supplies contract/tests | — |
| 20 | Travel advice | Claude | done |
| 21 | Expand, gather, chunk | Claude | done (Kuttanad live check 2026-12-13) |
| 22 | Task 6 extract | Piotr + Claude | — |
| 23 | Task 7 consolidate | Piotr + Claude | — |
| 24 | Dossier, twins, evals | Claude | — |
| 25 | Draft + lint | Claude | — |
| 26 | Task 8 verify | Piotr + Claude | — |
| 27 | Approve + full publish | Claude | — |
| 28 | Ship 7 pipeline entries | Piotr | — |

## Plan changes from Phase 0 (not yet in the plan text)

- Text licence CC BY-NC-SA 4.0 (Piotr, 2026-12-16), not CC BY-SA; images policy unchanged.

- River points are set by hand and must pass the 3× HydroRIVERS ratio before the river panel shows (GloFAS put the Hooghly ~5 km west of its channel).
- GloFAS via Open-Meteo starts 1997-01-01 (nulls before): backfill from 1997, climatology 1997–2021 instead of 1991–2020.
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
- "When to see it": a month counts as rainy at a normal of ≥ 150 mm (`CLIMATE.rainyMonthMm` in `site/src/site.ts`): Salt Lake "Jun–Sep", Kuttanad "Apr–Nov". Keep 150?
- The plan puts the "When to see it" text in `mart_entry_facts` (task 2). Claude built it in the site (`rainyMonthsLine`, `riverPeakLine` in `site/src/data.ts`), like the existing water and drains lines; the draft can't cite it until the same rule is in the facts mart. Keep it site-side, or move it into task 2?
- Review `config/scope.yaml`: 24 core countries (South, Southeast, East Asia incl. HK, MO); out: Central Asia and Mongolia (northern season), Afghanistan and North Korea.

## Icebox (commercial ideas, 2026-12-13; nothing scheduled)

- **Text licence: decide before step 5** (a CC licence can't be withdrawn from text already published). CC BY-SA lets anyone resell entries; CC BY-NC-SA keeps book and licensing options (code stays MIT) but blocks free reuse by guides and Wikipedia.
- **Measure demand:** email list + cookie-free visit counter (accounts, so ask first; the plan says no analytics in v1).
- **Go/no-go, 12 months after v1 at ~1 entry/week:** ≥ 1,000 subscribers and returning readers → grants, book proposal, paid tier; under ~300 → stays a hobby.
- **Audience:** armchair readers, trip planners, teachers (Ask Maps and Lens already serve the traveller on the spot). Depth over breadth: a few hundred strong entries.
- **Distribution:** data panels on r/geography, r/MapPorn, country subreddits, Hacker News.
- **Grants once 10+ entries are live:** calls matching Season 2 (National Geographic's 2026 Mekong call: up to $20,000).
- **Only if charging (ads, subscriptions):** Open-Meteo's free tier is non-commercial (donations ok; ERA5 needs the Professional plan) → ERA5 from Copernicus; move hosting off GitHub Pages. Fits ~$50/month.
- **Later:** mobile app, cloud models (they don't test demand).

## Facts a new session needs

- Site preview with data: copy `tests/fixtures/marts/*.json` (and `data/databranch/marts`, `state`) into a scratch folder, `ATLAS_DATA_BRANCH=<folder> npm run build` in `site/`, then serve a folder holding a symlink `atlas-of-why → site/dist` and open `/atlas-of-why/stories/layout-sample/` (the CSS is an external file under the base path, so serving `dist` at `/` shows unstyled charts). Headless Chrome screenshots work for SVG panels, not the WebGL map.
- Piotr's dbt specs live in `dbt/models/_climate.yml` and `_pulse.yml` with `config: {enabled: false}` on unit tests (and `{{ config(enabled=false) }}` in `mart_entry_river_snap.sql`) until his models exist; dbt only warns about the missing models. dbt unit tests can't take Parquet sources as input.
- The throwaway reference implementations for tasks 1–3 (used to prove the tests pass and to make the fixture marts) were deliberately not kept.
- Step 15 needs a claims contract first (`claims/<slug>.json`, written at publish, step 27): source watch checks the quotes listed there. Define it as part of Claude's half of 15.

- Local folder: `~/Documents/Code/projects/atlas_of_why`, its own git repo (remote `piotr-malek/atlas-of-why`) inside Piotr's projects workspace, which is a different repo. The Phase 0 test repo `atlas-phase0-test` was deleted after A11/A12.
- Laptop: M4 Air, 32 GB, macOS; `uv` 0.13.7, Python 3.13.7, `gh` logged in as piotr-malek, Ollama installed. Models pulled: gemma4:26b, bge-m3, qwen3-embedding:0.6b.
- `OPENALEX_API_KEY` is set in `~/.zshrc` (never read or print it).
- Plan master: Claude Doc https://claude.ai/artifact/11Cqh3EmNgzPRTfVoC5Epw, mirrored in `docs/plan.md`.
- Project email and ntfy/healthchecks.io accounts: not created yet (Piotr's one-time setup, needed by step 16). Until the email exists, "Suggest a correction" links to a GitHub issue; set `correctionsEmail` in `site/src/site.ts` when it does.
- Node 24.24.0 via asdf, pinned in `.tool-versions` (Astro 7.5 needs ≥ 22.23.4). Site commands run in `site/`: `npm ci`, `npx astro check`, `npm run build`. Set `ASTRO_TELEMETRY_DISABLED=1`.
