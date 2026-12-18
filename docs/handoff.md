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

## Writing method (2026-12-18 evening, IN PROGRESS: resume here)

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

## Plan changes (not yet in the plan text)

- Text licence CC BY-NC-SA 4.0. Gold entry drafts live in the workbench, not `evals/gold/`.
- Alerts go to Slack `#ntf` (Apprise `APPRISE_URLS`), not ntfy or a phone; healthchecks.io alerts there too.
- River points set by hand, must pass the 3× HydroRIVERS ratio [C40]. GloFAS from 1997 (climatology 1997–2021).
- ERA5 recent window 400 days (season-to-date needs up to 12 months back).
- `entry-assets` caps new points per run (4). SPARQL: QLever first. Wikipedia cited by `oldid`.
- Discovery: Wikidata places with coordinates outside HydroBASINS and > 20 km from the sea are `out_of_area`.
- Legacy-font PDF paragraphs (> 15% Latin-1 symbols) are dropped at fetch.
- Dossier runtime borderline (extract alone 25 min for 120 chunks); levers: chunk cap ~90, MTP variant.

## Facts a new session needs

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
