# Handoff

Last updated: 2026-12-12, step 6 in progress. Read this first; it is enough to resume without reading the code.

## Current state

- **Phase 0 (assumption checks): done.** All 15 pass, most with a small plan change. A9: gemma4:26b fits (17 GB, no swap) but the estimated dossier time is 47 min vs the 45-min target; step 4 benchmarks the MTP variant. Details: `docs/assumptions.md`, `docs/models.md`.
- **Step 1 (repo skeleton): done.** Public repo `piotr-malek/atlas-of-why`, private workbench `piotr-malek/atlas-of-why-workbench` cloned into `data/workbench/`. CI (ruff, pytest, `atlas check-config`) green on the first push.
- **Step 2 (site shell): done.** Live at https://piotr-malek.github.io/atlas-of-why/ (Astro 7.5 in `site/`, deployed by `build-site.yml` on pushes touching `site/**` or `config/**`). Story schema in `site/src/content.config.ts`; entry layout `site/src/pages/stories/[slug].astro`; MapLibre + OpenFreeMap load only on tap (`LazyMap.astro`, CSS injected on tap). One placeholder entry, `layout-sample` (noindex, out of RSS and sitemap). Lighthouse mobile: performance/accessibility/best practices 100 on home and entry, 5 KiB before the map.
- **Step 4 (laptop core): done.** `atlas init` (idempotent migrations + reference data from config), `atlas status` (tables, runs per step, stale outputs), `atlas smoke` (live gemma4:26b JSON answer + bge-m3 embedding, logged in `runs`; second call served from the run log). Modules: `db.py`, `migrations/001_initial.sql`, `http.py` (UA, per-host rate limit, retries + Retry-After, base64 disk cache), `runs.py` (`run_once` keyed on step + entity + input hash + prompt version + model), `llm.py` (versioned prompt files, Ollama `/api/chat` with JSON-schema `format`, one retry on invalid JSON), `embed.py`. 30 tests. On the laptop run the CLI as `uv run python -m atlas …` (see CLAUDE.md Mac quirk). Deferred: embedding model choice (needs gold sources, track 2) and the MTP benchmark (only if dossiers are too slow).
- Ollama facts: the native API honours `num_ctx` on the MLX runner (checked with `ollama ps`); the MTP variant is not installed, benchmark it only if dossiers are too slow.
- **Step 6 (Claude's half): in progress.** Done: `config/points.yaml` (3 gold points; Salt Lake river point moved onto GloFAS's Hooghly) + `Point` model/check; `atlas/databranch.py` `publish()` (own paths only, fetch → rebase → push, 8 retries; tested with two racing clones); `atlas/alerts.py` report_failure/report_success via `gh` (tested with a fake). Left: create the orphan `data` branch on GitHub, `atlas-data` commands (publish, report-failure, report-success, points-changed, era5 wiring), ERA5 contract + recorded fixtures + failing tests for Piotr, dbt skeleton + CI target, `entry-assets.yml` (climate part), `weekly-refresh.yml` shell, the `yours` issue for task 1.
- No data branch yet.

## Next step

1. Step 6, Claude's half: orphan `data` branch; `atlas-data publish` (writes only its own paths, fetch → rebase → push, 8 retries with jitter); `atlas-data report-failure <workflow>` (one open issue per workflow labelled `workflow-failure`, closed on the next green run; pattern from `jobradar-eu/.github/workflows/source-health.yml`); dbt project skeleton (`dbt/`, dbt-duckdb, a `ci` target reading fixture Parquet, staging models as thin views so unit tests use `ref()`); `weekly-refresh.yml` shell; `entry-assets.yml` climate part; `config/points.yaml` with the 3 gold points.
2. Task 1 for Piotr (ERA5 extractor): open a GitHub issue labelled `yours` with goal, Pydantic contract (in the repo), recorded Open-Meteo fixtures for one point, failing pytest tests, the plug-in point (`atlas-data era5 --point ...` called by `entry-assets.yml` / `weekly-refresh.yml`), acceptance criteria and a hint ladder. Don't write the extractor.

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
| 6 | Data branch, `atlas-data publish`, dbt skeleton; task 1 ERA5 extractor | Claude + Piotr | next (Claude's half) |
| 7 | Gold #2 Kuttanad | Claude (track 2) | — |
| 8 | Task 2 climate dbt; climate panel | Piotr + Claude | — |
| 9 | Gold #3 Sri Lanka tanks | Claude (track 2) | — |
| 10 | Judgment pack | Claude (track 2) | — |
| 11 | Seen from space | Claude | — |
| 12 | Task 3 river pulse; river SVG, ratio test | Piotr + Claude | — |
| 13 | Static hydrography + halves | Claude | — |
| 14 | Water seasonality | Claude | — |
| 15 | Task 4 source watch; workflow, issues | Piotr + Claude | — |
| 16 | Heartbeat, ntfy, healthchecks.io, start 4-week clock | Claude | — |
| 17 | Task 5 discovery; matrix workflow | Piotr + Claude | — |
| 18 | Season shortlist + questions | Claude | — |
| 19 | Task 9 triage page (FastAPI) | Piotr; Claude supplies contract/tests | — |
| 20 | Travel advice | Claude | — |
| 21 | Expand, gather, chunk | Claude | — |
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
- Satellite reads run only in Actions (2 s/point there, minutes from the laptop).
- Dossier runtime is borderline (47 min est.); levers: MTP variant, chunk cap ~90.

## Open questions for Piotr

- Review `config/forces.yaml`: 20 forces drafted by Claude (the brief's list was never saved). Rename, merge or add freely.
- Review `config/scope.yaml`: 24 core countries (South, Southeast, East Asia incl. HK, MO); out: Central Asia and Mongolia (northern season), Afghanistan and North Korea.

## Facts a new session needs

- Local folder: `~/Documents/Code/projects/atlas_of_why`, its own git repo (remote `piotr-malek/atlas-of-why`) inside Piotr's projects workspace, which is a different repo. The Phase 0 test repo `atlas-phase0-test` was deleted after A11/A12.
- Laptop: M4 Air, 32 GB, macOS; `uv` 0.13.7, Python 3.13.7, `gh` logged in as piotr-malek, Ollama installed. Models pulled: gemma4:26b, bge-m3, qwen3-embedding:0.6b.
- `OPENALEX_API_KEY` is set in `~/.zshrc` (never read or print it).
- Plan master: Claude Doc https://claude.ai/artifact/11Cqh3EmNgzPRTfVoC5Epw, mirrored in `docs/plan.md`.
- Project email and ntfy/healthchecks.io accounts: not created yet (Piotr's one-time setup, needed by step 16). Until the email exists, "Suggest a correction" links to a GitHub issue; set `correctionsEmail` in `site/src/site.ts` when it does.
- Node 24.24.0 via asdf, pinned in `.tool-versions` (Astro 7.5 needs ≥ 22.23.4). Site commands run in `site/`: `npm ci`, `npx astro check`, `npm run build`. Set `ASTRO_TELEMETRY_DISABLED=1`.
