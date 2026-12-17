# Handoff

Last updated: 2026-12-17, 09:35. Claude builds all remaining code (Piotr's tasks 1–9 included), then the content; Piotr approves and edits all content. Read this first; older step detail is in `docs/handoff_archive.md`.

## Decisions of 2026-12-16 (Piotr, before a long time off)

- **All of Piotr's coding tasks are Claude's now.** Piotr stays approver and editor of all content.
- **Gold stories stay drafts** in the private workbench (`data/workbench/gold/<slug>/entry.md`); nothing public, no Wayback saves, until Piotr approves. `evals/gold/<slug>/claims.json` (the truth set: source quotes only) is in the public repo, as the plan says.
- **Text licence: CC BY-NC-SA 4.0.** Code MIT.
- **Pipeline LLM: local Ollama only** (gemma4:26b, bge-m3). No paid API.
- **Open items: Claude decides** and lists them below for Piotr to veto.

## Decisions for Piotr to veto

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

## Current state

- **Every code step is built**, evals included (`atlas eval recall|precision|sensitivity|runtime --slug S`). Tests: 192 pytest + dbt CI build green. `scratchpad check.sh` runs ruff, pytest and the dbt CI build: CI broke once because only pytest ran locally.
- **Tasks 1–3 (ERA5, climate dbt, GloFAS + pulse dbt): done** (`atlas/sources/{era5,glofas,rows}.py`, `dbt/models/*/stg_era5_daily…mart_entry_pulse`). entry-assets run 49907826361 backfilled all 3 points; ERA5 recent data reaches back 400 days (`SEASON_DAYS`) so season-to-date facts exist. Facts live: Salt Lake 1,620 mm/yr, July wettest; Kuttanad 2,900 mm, June; Sri Lanka 1,190 mm, November.
- **Task 4 (source watch): done.** `atlas/sourcewatch.py`, `atlas-data source-watch`, `source-watch.yml` (Mon 01:17), marts `mart_source_status`, `mart_entry_verified`; one "Re-verify: <slug>" issue per entry; `atlas sync` marks entries re-verify. Site shows the last-verified date from the mart.
- **Task 5 (discovery): done.** `atlas/discovery.py` (QLever first, WDQS fallback; MediaWiki API by POST), `discovery-refresh.yml` (matrix per country, merge job: `hotspots-place` → dbt `+mart_hotspots` → publish). Fixed on 2026-12-16: places abroad or at longitude 0 (kind `out_of_area`), places listed under two countries (one row per qid, as `stg_hotspots`), and the nearest-sea lookup (10× faster). **Run 49928067062 published 49,827 places**; issue #7 closed itself.
- **Step 18 (season + questions): done (v2, 2026-12-17 08:10).** First run (prompt v1, 02:03): 810 cards; ~25 of the top 100 concrete puzzles; Indian states, a time zone and the Supreme Court were hotspots (place kinds lacked India and Sri Lanka). Re-run after place kinds v2 + questions prompt v2: shortlist of 300 without provinces (settlement 201, admin_area 31, heritage 23, protected_area 13, other 5); **339 cards** (+3 gold), 70% Ganges–Brahmaputra; about half concrete puzzles (Brahmaputra's 1897 shift, Sreemangal's 520 mm day without floods, Taunggyi on ridges, Hulhumalé pumped from the sea floor, Attock's Bengal boat builders). Still common: "How did river X help Y become a capital/hub" templates; a few off theme (Tagore's university, Humayun's tomb garden). Ready for triage (`atlas triage`).
- **Gold re-digs** (chain since 08:10, `data/logs/season-chain-v2.log`, paused 08:36–09:09 by lid-close sleep): Sri Lanka and Kuttanad done, Salt Lake running (expected end ~10:15). Kuttanad: recall 29% in the dossier (was 19%), 52% extracted (was 38%), precision 27/30 (was 22). Queued to start when it ends (`data/logs/gold-chain3.log`, scratchpad `chain3.sh`): Kuttanad and Salt Lake re-run extract → dossier from cached LLM answers (wider spans, all groups), Sri Lanka full re-dig with round-robin fill; recall + precision for all three (~1 h).
- **Task 9 (triage page): done.** `atlas triage [s01] [--port 8765]` → http://127.0.0.1:8765/. Card view keys: k keep, s skip, l later, n note, u undo; no more than 2 cards in a row from one system; novelty re-rank after every keep. Table view `/table` with country/system/decision/min-score filters and bulk keep/skip/later.
- **Tasks 6–8 + steps 24/25/27 (extract, consolidate, dossier, draft, lint, verify, approve, publish): done.** `atlas dig Q [--until expand|gather|chunk|extract|consolidate|dossier]`, `atlas draft Q`, `atlas lint SLUG`, `atlas verify SLUG`, `atlas approve SLUG`, `atlas publish SLUG --out DIR` (dry run), `atlas entries`. Quotes match by NFKC normalisation + rapidfuzz ≥ 95 + unchanged numbers (`atlas/quotes.py`); rejected claims go to `claim_rejections`. Overrides in `workbench/overrides/<slug>.yaml` (`key: reason`).
- **Kuttanad live run (gold-kuttanad):** extract 120 chunks in 25 min → 265 claims, 49 rejected (most from a PDF in a legacy Malayalam font: such paragraphs are now dropped at fetch); consolidate → 222 groups (78 solid); dossier OK (9 points, 0 dropped refs). Pipeline draft v3 (markers normalised, one retry when a section is short): 543 words, lint 0 errors; verify 17 of 34 sentences supported, 14 open (mostly uncited scene sentences). In the workbench: `drafts/kuttanad.md`, `verify/`.
- **Evals on the 3 gold questions** (`evals/results/README.md`): baseline recall in the dossier 15–22% (target 60%), now 29–31% after gather v2; precision 22–27/30 (target 27); verify sensitivity 10/10 with all originals supported; runtime 18–52 min. LLM answers are capped at 4,096 tokens; extract skips a chunk whose answer stays invalid. Recall now also reports `recall_cited` (gold facts in groups the dossier cites).
- **Gold content (track 2):** Salt Lake: 61 claims, 12 sources, 6 conflicts; entry draft 607 words, lint clean. Kuttanad: 48 claims, 10 sources (English + Malayalam), 3 conflicts; entry draft 621 words, lint clean. Sri Lanka tanks: 68 claims, 7 sources (English + Sinhala), 5 conflicts; entry 713 words, lint clean. Claims are built by a check that every quote matches its source text exactly.
- **Public history note:** commit 80eb66a briefly put the Salt Lake draft in `evals/gold/salt-lake/entry.md` (removed in the next commit). Purging it needs a force-push: Piotr's call.

## Next step

1. When the chain finishes: record Salt Lake (baseline dossier recall 15%, 33% extracted, precision 23/30), then run `chain3.sh` under `nohup caffeinate -i` and record its results. Salt Lake's gather took Sambhar Salt Lake, Harike Wetland and Tso Kar (other Indian Ramsar sites, from the main article's links): "pages naming the country first" promotes them; consider a cosine floor or making the country only a tie-break.
2. **Dossier cut: done (dd9a24d).** The first 90 groups kept 21 of 37 found gold facts (Sri Lanka) and 14 of 25 (Kuttanad); all groups keep them all; cosine ordering does no better. Cap now `dossier_max_groups` = 300 with num_ctx 16384 (231 groups ≈ 8.5k prompt tokens). Check that the draft still fits its 16k context with ~250 groups and that the dossier cites late groups (`recall_cited`).
3. Recall: press search (Mongabay, Groundviews) is in since 07:40 and runs in the chain's re-digs; Scroll, Down To Earth and Al Jazeera have no open search. Thanneermukkom Bund and Bidyadhari River are not linked from the main articles at all.
4. **Precision: span widening done (bb3680b).** A claim's stored span now starts up to 2 sentences earlier (same paragraph) when they hold a word or number of the claim the quote lacks (`span_widen_sentences`). Sri Lanka offline: 7 of 8 failed claims gain their missing subject; 81 of 249 spans widened, mean 148 → 212 chars. The precision sample keeps the same 30 claim ids, so chain3 gives a clean before/after.

## Piotr's one-time setup (still open)

- **healthchecks.io** (account made 2026-12-17): 4 checks with cron schedules in UTC and 1-day grace (heartbeat `21 7 * * 1`, source-watch `17 1 * * 1`, weekly-refresh `43 2 * * 3`, seen-from-space `37 4 * * 6`); their ping URLs as Actions secrets `HC_HEARTBEAT`, `HC_SOURCE_WATCH`, `HC_WEEKLY_REFRESH`, `HC_SEEN_FROM_SPACE` (`gh secret set NAME`). Then Claude dispatches each workflow once to see the check go green.
- **No ntfy** (Piotr 2026-12-17: the project stays on the laptop, no phone). Alerts are email only: GitHub issue notifications (failure issues, heartbeat comments on pinned #4) and healthchecks.io's email integration. `NTFY_TOPIC` stays unset; `notify.send` then does nothing.
- Done 2026-12-17: project email atlasofwhyhq@gmail.com (site `correctionsEmail`, e384be1); issue #4 pinned.
- Review the gold drafts in the workbench (Piotr will do it once the code work is finished).

## Build order (Piotr's decision, updated 2026-12-16)

Track 1 code: all Claude's. Track 2 content: Claude researches and drafts; Piotr reviews and approves. Track 3 Piotr: review, triage, step 28.

## Step checklist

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

## Plan changes (not yet in the plan text)

- Text licence CC BY-NC-SA 4.0. Gold entry drafts live in the workbench, not `evals/gold/`.
- Alerts by email only (no ntfy push, [C14] and 5.6): healthchecks.io alerts through email, not ntfy.
- River points set by hand, must pass the 3× HydroRIVERS ratio [C40]. GloFAS from 1997 (climatology 1997–2021).
- ERA5 recent window 400 days (season-to-date needs up to 12 months back).
- `entry-assets` caps new points per run (4). SPARQL: QLever first. Wikipedia cited by `oldid`.
- Discovery: Wikidata places with coordinates outside HydroBASINS and > 20 km from the sea are `out_of_area`.
- Legacy-font PDF paragraphs (> 15% Latin-1 symbols) are dropped at fetch.
- Dossier runtime borderline (extract alone 25 min for 120 chunks); levers: chunk cap ~90, MTP variant.

## Icebox (commercial ideas, 2026-12-13; nothing scheduled)

- Measure demand (email list + cookie-free counter: accounts, ask first). Go/no-go 12 months after v1: ≥ 1,000 subscribers → grants, book, paid tier.
- Audience: armchair readers, planners, teachers. Distribution: r/geography, r/MapPorn, HN. Grants once 10+ entries are live.
- If charging: Open-Meteo free tier is non-commercial → ERA5 from Copernicus; move hosting off Pages.

## Facts a new session needs

- Laptop CLI: `uv run python -m atlas <cmd>` (Mac quirk). `atlas-data` locally: `uv run python -c "import sys; from atlas.data_cli import app; sys.argv=['atlas-data', ...]; app()"`.
- The local DuckDB is locked while a pipeline command runs; read it with `duckdb.connect(path, read_only=True)` only when nothing writes.
- Don't commit code or config changes a running chain will reach: steps import their modules lazily while settings stay cached from process start (2026-12-17: Salt Lake's dossier step died with `KeyError: dossier_max_groups`).
- Logs of long runs: `data/logs/`. Start long runs with `nohup caffeinate -i …` (the hold ends with the run; see CLAUDE.md).
- Site preview with data: see `docs/handoff_archive.md` (Step 2/11 detail). `npx astro check` in `site/` (Node 24 via asdf), `ASTRO_TELEMETRY_DISABLED=1`.
- Laptop: M4 Air 32 GB; Ollama models gemma4:26b, bge-m3, qwen3-embedding:0.6b. `OPENALEX_API_KEY` in `~/.zshrc` (never read or print it).
- Plan master: Claude Doc https://claude.ai/artifact/11Cqh3EmNgzPRTfVoC5Epw, mirrored in `docs/plan.md`.
- 4-week unattended clock 2026-12-12 → 2027-01-09 (heartbeat comments on issue #4).
