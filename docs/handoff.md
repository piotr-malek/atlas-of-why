# Handoff

Last updated: 2026-12-18, 10:35. Claude builds all remaining code (Piotr's tasks 1–9 included), then the content; Piotr approves and edits all content. Read this first; older step detail is in `docs/handoff_archive.md`.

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

## Method comparison (2026-12-18, IN PROGRESS: resume here)

**Resume here (new chat):** recommendation to Piotr = gemma reads, Claude writes (copies D/E below). Asked him whether to run Next (1) cheap source finding and (2) engagement writer prompt, Opus vs Sonnet (~$1.50 list-equivalent); no answer yet, ask again. Copies for him to read: `data/workbench/experiments/2026-12-18-method/out/salt-lake-strict-gemma.md` (D), `…-strict-gemma-sonnet.md` (E), `…-strict.md` (B), `…-hybrid.md` (C). Handoff is ~26 KB: trim it (move old step detail to the archive).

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
- **Next:** (1) cheap source finding: Sonnet WebSearch-only call returning 12–15 URLs (no page reading) and/or the local gather (Wikipedia, OpenAlex, press), compared with Opus's 10; (2) engagement rules in the strict writer, Opus vs Sonnet, Piotr picks by reading; (3) rerun `atlas verify` kuttanad + sri-lanka-tanks.
- Piotr's rules from the design review, also for prompts/style guide: a range across sources is just a range ("800 to 1,000"), "sources disagree" only for real contradictions; never tell readers anything was "matched by code".

**Design: Delta (green) chosen** (Piotr 10:20). His one comment (science note looked better in the right column) applied on the canvas. **Site restyled (1e8fb7c):** dark contour hero, tabs, optional key-figure tiles (`figures`), right rail (science-note cards with optional `diagram` rows, sourcing card, map), note opens in a right-hand drawer, open-questions card with "Send a source" buttons; fonts via fontsource; build drops the Opening heading and folds each reader question. Still to do on the site: inline "No source yet" boxes (needs a marker from the drafter), photo picking (Wikimedia), `figures` from the drafter.

**Chain still running** (`data/logs/season-cards-verify.log`): `atlas season s01 --no-overpass` (Overpass API and two mirrors down: OSM visibility set neutral 0.5 for all; rerun with Overpass later) → `atlas questions s01` (65/300 at 10:20) → `atlas verify` for the three gold stories.

## Depth rework (2026-12-17 evening)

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

## Current state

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
## Next step

0. **Piotr reviews the v2 gold stories** (made by `atlas story`, 2026-12-17 evening): `data/workbench/drafts/<slug>.md` for salt-lake, kuttanad, sri-lanka-tanks, each next to `data/workbench/reviews/<slug>-<hash>.md` (checklist + questions a reader still has), `data/workbench/verify/<slug>-<hash>.md`, and its science notes in `data/workbench/notes/`. The old hand-written versions stay in `data/workbench/gold/<slug>/entry.md` (their entries now point at the drafts; `atlas gold-import <slug>` would switch back). He edits files directly; questions as `<!-- Piotr: ... -->`. Then `atlas lint` + `atlas verify` (one call), overrides or fixes, `atlas approve` each note and story, ask before `atlas publish <slug>` (it publishes the story's linked notes with it).
1. **Piotr triages the regenerated cards** (`atlas triage`), written by Sonnet for the new Season 1 shortlist (Thailand's Chao Phraya and Mekong included).
2. Then `atlas story <question>` for each kept card (about 10–15 min each on Claude; a full usage window stops it cleanly, rerun the same command later).
3. Piotr's call, still open: purge commit 80eb66a (briefly held the Salt Lake draft) from public history with a force-push, or leave it.
4. Open (old pipeline, now the fallback only): dig recall gap in gather, draft recall, precision 26/30. Low priority while Claude does the research.

## Piotr's one-time setup (still open)

- **healthchecks.io: done 2026-12-17.** 4 checks (cron in UTC, 1-day grace), each workflow run once and green.
- **Slack: done 2026-12-17** (Piotr: native Mac notifications; reverses [C14]). App "Atlas of Why" with an incoming webhook to `#ntf` as Actions secret `APPRISE_URLS`; healthchecks.io's Slack integration posts to `#ntf` too. Heartbeat dispatched 09:48: green, comment on #4. Alerts only for now (Piotr declined the mission-control extras).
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
- Alerts go to Slack `#ntf` (Apprise `APPRISE_URLS`), not ntfy or a phone; healthchecks.io alerts there too.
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
- Human-readable explainer for Piotr (how everything works, choices, science, status): Claude Doc https://claude.ai/artifact/8VywQDtyhdqzpfLf5Poy6a (2026-12-17); keep it in step when the architecture or the numbers change.
- Plan master: Claude Doc https://claude.ai/artifact/11Cqh3EmNgzPRTfVoC5Epw, mirrored in `docs/plan.md`.
- 4-week unattended clock 2026-12-12 → 2027-01-09 (heartbeat comments on issue #4).
