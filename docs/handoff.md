# Handoff

Last updated: 2026-12-22. Read this first. History and older detail are in `docs/handoff_archive.md`, which you rarely need.

## State in one paragraph

The data platform (GitHub Actions, dbt, the `data` branch), the site (Astro, Delta design) and the laptop CLI are built. On 2026-12-16 Piotr handed all coding to Claude; he approves and edits all content. Stories are made by **`atlas story <question_id>` (pipeline v6, 2026-12-19)**. **Live since 2026-12-19:** the three gold stories (salt-lake, kuttanad, sri-lanka-tanks) and their eight science notes, made by v6 and published on Piotr's instruction (8d729cc). 606 question cards wait for Piotr's triage.

## Standing decisions (Piotr)

- **Content:** drafts live only in the private workbench (`data/workbench`, repo `piotr-malek/atlas-of-why-workbench`) until Piotr approves them (2026-12-19 he approved publishing the three gold stories once they passed the pipeline). Ask before `atlas publish`, before any dependency that needs an account, and before any new kind of cloud-model call (give a cost estimate). Text licence CC BY-NC-SA 4.0, code MIT.
- **Models:** no paid API. Claude Code headless (`claude -p`, Piotr's subscription) plans, finds sources, writes, checks and repairs. Local Ollama (gemma4:26b reads pages, bge-m3 embeds) does the bulk reading for free.
- **Writing (Piotr's reviews, 2026-12-18):** engagement is the key. Stories must read as stories, not fact lists. Open on something happening; at most 2 numbers per paragraph, the rest go to key-figure tiles; never mention "sources" or "one source says"; a range is just a range ("800 to 1,000"), "sources differ" only for a real contradiction. Up to about 1 in 6 sentences may be the writer's unmarked framing ("most likely"), never holding a number, date, name or new fact. All of this is in `docs/style_guide.md` (v4) and `atlas/prompts/narrative.md`. Piotr called the Salt Lake copy written this way (`data/workbench/experiments/2026-12-18-method/out/salt-lake-narrative-n2-opus-repaired.md`) "excellent": it is the quality bar.
- Earlier config decisions (forces, scope, place kinds, rainy month ≥ 150 mm, briefs, recall cosine 0.75, press sources) are kept as they are; the reasons are in the archive under "Decisions for Piotr to veto".

## How `atlas story` works (v6)

`uv run python -m atlas story <question_id> [--slug S] [--refresh]`. Every model call is cached in the `runs` table, so after a full usage window (exit code 2) the same command resumes.

| step | who | code | cost per story (list-price equivalent) |
|---|---|---|---|
| plan: section whys, 10–12 reader questions, glosses, Wikipedia titles, scholarly queries | Sonnet | `plan.py`, `prompts/plan.md` | ~$0.02 |
| find: 12–15 URLs from WebSearch only, no page reading | Sonnet | `read.find`, `prompts/find.md` | ~$0.10 |
| local gather: Wikipedia + references, Wikivoyage, region briefs, Mongabay/Groundviews, OpenAlex, gazetteers (≤ 25) | code | `gather.local` | free |
| read every page in 7k-char passages; code keeps a claim only if its quote is on the page; near-duplicates dropped (cosine 0.92) | gemma | `read.read`, `prompts/read.md` | free, ~50 s a page, ~30 min |
| write the narrative (spine, figures, reader questions, markers on every factual sentence) | Opus | `draft.write_story`, `prompts/narrative.md` | ~$0.45 |
| science notes: Sonnet WebSearch finds pages (`prompts/notes_find.md`), gemma reads Wikipedia + those pages (claims capped at `[notes] max_claims`, round-robin across questions), Sonnet writes (`prompts/notes_write.md` v2, no tools); each new note then goes through `gaps.close` | Sonnet + gemma | `notes.read_by_gemma`; `[notes] reader = "sonnet"` switches back to the old Sonnet-reads path (`notes.fetched`) | old path ~$0.38 (upper bound); new ~$0.10–0.15 per note set + repair |
| **close** (merged 2026-12-21, ee82594): verify once; round 1 Opus repairs every gap (`gaps.find`: open verify items, note-only sentences, blocked-site citations, "what you'll see" from < 4 sites, over-length sections); round 2 first has Sonnet find + gemma read pages for the gaps still open (`g…` claims, `research/<qid>.gaps.json`), then repairs; re-verify only changed sentences; first-reader review once at the end; `gaps/<slug>-<hash>.md` lists what is left | Sonnet + gemma + Opus | `gaps.close`, `repair.repair` (one merged call, `prompts/repair.md` v4; claim list in the system prompt so it is cached across calls: 2nd call $0.0075 vs $0.105) | not yet measured on a full story |

After the visitor block, `atlas story` (via `_visit`) also writes the **this-week lines** (`visit.write_now`, Sonnet, `prompts/now.md` v2: what low / usual / high water means here, from the story's own checked sentences plus the 40 claims bge-m3 ranks closest; front matter `visit.now_low|now_usual|now_high`, verified like the visitor block) and the **places** (`places.find`: gemma lists names per paragraph plus names ending in Wewa, Lake, Bhery, Barrier…; Wikidata then Nominatim place each within 40 km of the pin; `places/<slug>.yaml` in the workbench, Piotr checks the pins at review; `atlas publish` copies them into `site/src/places.json`). Alone: `atlas now <slug>` (writes only those lines, then verify; never `atlas visit` on a hand-edited visitor block, it rewrites it from cache) and `atlas places <slug>`.

`cost_usd` is now logged per call in `runs` (migration 004): `SELECT step, sum(cost_usd) FROM runs WHERE … GROUP BY 1`. `atlas gaps <slug> [--url U …]` runs the gaps step alone, with extra pages to read. Repeats are only listed for the editor (auto-fixing them cut hooks in all four test runs). `config/settings.toml` `[read] blocked_hosts` (airial.travel) and `[gaps]` hold the thresholds. Pages that refuse bots (MDPI, unipi.it, ekwma.wb.gov.in) come back "not fetchable": a human must read those.

Outputs, all in the workbench: `plans/`, `research/<qid>.json` (pages, kept and rejected claims), `drafts/<slug>.md`, `notes/`, `reviews/`, `verify/<slug>-<hash>.md|json`, `overrides/<slug>.yaml` (accepted sentences). Then Piotr edits, `atlas lint`, `atlas verify`, `atlas approve`, and (only after asking) `atlas publish`. **Piotr reviews from `to-review/`** (`atlas inbox`, also rebuilt after every verify, now, approve and publish): `README.md` lists each entry not approved for its current text, with flagged and new-sentence counts; `<slug>.md` has the sentences to decide (flagged without an override, plus sentences not in the approved version of a live story), map pins that differ from the site, and the full story with those sentences numbered. Overrides are already applied there. **Review loop (since 2026-12-22):** `atlas inbox --prs` keeps one PR per page in the workbench repo (branch `review/<slug>`, file `to-review/<slug>.md`, never merged; `to-review/` is untracked on main via `.git/info/exclude`). Piotr comments on lines and sets the label `approved` or `needs changes` (GitHub blocks approving your own PR). On his go: read labels and comments (`gh pr view <n> --comments`, `gh api repos/piotr-malek/atlas-of-why-workbench/pulls/<n>/comments` for line comments); for approved run `atlas approve` + `atlas publish` (after asking); for needs changes edit, verify, `atlas inbox --prs` (pushes onto the branch), reply on each comment, swap the label back. PRs of entries approved for their current text are closed automatically. Open now: #1–#15 (6 stories, 9 notes).

**Why this design (experiments 2026-12-18, in `data/workbench/experiments/`):**
- **Finders** (`2026-12-18-sources/`), measured by gold-claim recall: Kuttanad 23/48 with Opus web research (~$2.20), 24 local only, 28 Sonnet + local. Sri Lanka 43/68, 39 and 44. The Opus finder was dropped.
- **Writer** (`2026-12-18-method/`): the sentence-by-sentence writer and style guide v3 produced fact lists, so they were replaced by Opus narrative writing. Sonnet as writer stayed choppy.
- **Repair:** Sonnet repairs copied neighbouring sentences and broke key links even with the v3 rules; Opus did neither. Both leave about 1 in 4 repaired sentences still only "partly" supported, hence the second round.

**First real run (2026-12-19, the three gold stories):** 38–40 pages and 540–860 claims each, gemma reading 40–70 min per story (longer pages than in the tests); Opus drafts read at the Salt Lake bar. After two repair rounds, 2–8 sentences per story were still "partly" supported; Claude (in session) edited those that overreached and wrote overrides (`overrides/<slug>.yaml`, with reasons) for fair paraphrases the checker itself called backed. The first-reader review scored 0–1 of 9 on all three: its checklist is stricter than Piotr's bar and was not used as a gate. Bugs found and fixed: the real DB lacked migration 003 (`atlas story` now runs `db.init()`), notes cited claims by number instead of stored id and never carried markers (`notes.cite`), lint did not check the site's 30-word dek limit.

## Visitor block and three new drafts (2026-12-21)

Piotr approved the location line and the "Now / visiting" block (gemma researches, Claude writes), had it added to the three live stories (published), and asked for three new drafts (Indus, Maldives, Inle), drafts only.
- **Visitor block (`atlas visit <slug>`, 0dd4c11):** Sonnet WebSearch finds 6–10 visitor pages (`prompts/visit_find.md`), plus Wikivoyage (place + linked, ≤ 3, not the country page) and the English Wikipedia article; gemma reads them for six fixed visitor questions (`visit.QUESTIONS`); claims load as `v001…` beside the story's `r…` (`research.load(prefix="v")`), saved in `research/<qid>.visit.json`. Opus writes `place` (name, region, country) and `visit` (see, getting_there, best_time, good_to_know) into the draft's front matter (`prompts/visit.md`); verify and repair cover those sentences; lint checks words (`[entry] visit_words`) and markers. `atlas story` runs it after the draft. Site: hero kicker = "name · region, country · Open in Maps", block under the hero with this week's river line. ~$0.3/story list price.
- **Done 2026-12-21 00:25:** visitor blocks for the three live stories researched (10–11 pages, 140–220 claims each), verified, lightly edited in session (plainer best-time lines, KSRTC glossed), approved and published (6aa5122, 57a2a88, c398097). Wayback was unreachable, so those runs saved no archive copies. One visitor source, airial.travel (an AI trip planner), backs only Salt Lake's "no ticket, few facilities": Piotr may want it swapped.
- **Picks:** Indus = Mohenjo-daro `Q5725-cf634a81` (did the Indus leave the city?); Maldives = Hulhumalé `Q1636296-68eef93c` (an island raised from pumped sand against sea-level rise); Inle = `Q1043461-8e4a9b18` (why the lake rises ~1.5 m in the rains). Inle Lake had no cards (outside the 400 pre-shortlist): `config/seasons/s01.yaml` `include:` lists it; `atlas season s01 --included-only` + `atlas questions s01 --qid Q1043461` wrote its cards. Points added for all three; data synced.
- **Drafts ready for Piotr (status verified, NOT approved):** `drafts/inle-lake.md`, `drafts/mohenjo-daro.md`, `drafts/hulhumale.md`; Salt Lake's draft is edited too (live site unchanged, needs approve + publish). After the gaps run (workbench 09588d5): Inle's mechanism now says no one measures the outflow [r177] and links the lake rule to its note (override f1ba40fe8a72, Piotr to check), Opening no longer repeats the stilts, Land and water 330 words (lint warns); Hulhumalé's sights name Central Park and Hulhumalé Mosque (tripoto, pack-lightly: blog-level); Salt Lake's visitor block drops airial.travel and with it "no ticket, few facilities" (no reliable source; Nalban's Rs 30 gate fee only on yometro), getting there now from Outlook Traveller; Mohenjo-daro: one repeated line cut. Repeats still listed in `gaps/` for Salt Lake (2) and Mohenjo-daro (1).
- **Verify is stricter on each pass:** re-checking an edited draft flags sentences an earlier pass accepted (2–6 per pass here); it took 3–5 passes per draft to clear.
- **read crash fixed (a150981):** gemma output cut off on long or Sindhi pages raised a ValidationError and killed `atlas story`; `read.read` now records that passage as rejected and goes on.

## Science notes (2026-12-21, done)

Experiment in `data/exp-notes` (outputs `exp-out/{old,new,v2,old-rerun}/`, `summary.json`, `summary2.json`): the old Sonnet-reads notes were smooth but only 3–12 of 13–20 sentences backed before repair; gemma v1 notes were collages; gemma v2 (story_form, one example place, no headings, 40-claim cap) backed 8–17 of ~21 before repair and read well. Not cheaper (Inle note set: old ≈ $0.24 + $0.30 repair, v2 ≈ $0.26 + $0.51), better grounded. **Piotr chose gemma v2** (87cf0ee: old path, `prompts/notes.md`, `[notes] reader` removed; repair v5 keeps notes general instead of naming the place a number came from).

**Done (workbench b06a070):** the 8 notes of Inle, Mohenjo-daro and Hulhumalé were replaced by 9 new ones (Mohenjo-daro gained `flood-recession-farming-river-silt`), each linked on the old anchor; overrides carried to the new sentence keys (`overrides/<slug>.yaml`, reasons updated). Each note went through `gaps.close`. Story sentences the re-check flagged were edited (corals "first line of defence", sediment "can travel to other reefs", the Sutlej dates, UNESCO's 1970s campaign, the Hulhumalé money and residents lines, bridge "since 2018") or accepted with reasons (Inle b0e2ee3e6925; Mohenjo-daro 46d4b6ee158e, a478c9a43b74, 0b32543f7c69; Hulhumalé fbab4e2e6737): all three stories verified, not approved. The notes still have open sentences: `gaps.close` left 14, but a later full `atlas verify` flagged 36 (mostly "many" vs "most" level quibbles); `flood-recession-farming-river-silt` still mixes places (Indus, Ghaggar-Hakra, Gujarat): Piotr to read. Lint applies story rules to notes (sections, notice, 700 words): errors on every note, ignore.
- The laptop DB lacked migration 004 (cost_usd): `review`, `notes`, `verify`, `eval` now run `db.init()` (9d87a51). DB backup before the rerun: `data/atlas.duckdb.bak-2026-12-21-notes`.
- Heartbeat failed 2026-12-21 when source-watch wrote its first `raw/sources/checks.parquet` (no `fetched_at`): freshness sources can name their column (502cbc5).

## Checker and note reuse (2026-12-21 night, built, not yet tried on a new story)

- **Verify converges (1ed8e15):** `atlas verify` reuses the latest report and re-checks only changed sentences plus their neighbours in the same section (`--refresh` checks all); a note link's target is no longer part of the sentence key (47 keys migrated in reports and overrides, workbench c46c8de). Checked: re-verifying the three drafts made no model call and kept them verified. Cause it fixes: a full re-check re-judged every sentence in a new call and found new problems each pass.
- **Note reuse:** notes carry a `covers` line (notes_write v3), kept in the workbench's `note_covers.yaml` (not the front matter: that would change approved notes' hashes); all 17 notes have one (written in session 2026-12-21); notes_find v3 sees "title: covers" and must reuse a note that explains the mechanism, even from another kind of place; `notes.match` (bge-m3) reuses the closest existing note when cosine ≥ `[notes] reuse_cosine` (0.9, a guess). **To do:** (1) Piotr may edit any line in `note_covers.yaml`; (2) calibrate `reuse_cosine` on known duplicates (lake-water-balance-seasonal-level vs lake-outlet-limits-monsoon-water-level-rise, the v1/v2/old pairs in `data/exp-notes/exp-out/`) against notes on different mechanisms; (3) watch the first new story's notes report (`matched`, `cosine`).

## Site round 2 (2026-12-22, from Piotr's and an agent's review; live since afdb501)

- Visiting block: four matching cards (fill, icon, one font size), notice list moved in (small Commons photos beside some items), collapsed to one line on phones; it opens with this week's river line plus the story's now line for the current band.
- Tabs: one row of neutral chips; open questions lost the red; story hero pill became "How this story is sourced". Markers: unboxed superscripts, 24 px tap target. Source lists: no numbers (they clashed with marker numbers), "cited N times"; sourcing card counts story sources plus the notes' extra ones.
- Story body: "Where it is" map after the opening (numbered pins from `site/src/places.json`, first mention in the text opens the pin); "The year here" after Land and water and "Seen from space" after People, inside the text; one Commons photo per section and notice photos (`site/src/photos.json`, now `{slug: {hero, sections, notice}}`, picked by Claude, Piotr may swap); on phones each note shows under the paragraph that first links it (notes already open in a bottom sheet). Next-story card + "Back to the map" before Sources; home page: story cards before the map, pins labelled.
- **Water month map** (replaces the five-shade months-with-water overlay, which was unreadable): `atlas-data water-months` reads the JRC monthly water history 2000–2021 per point (one 5 km window per year-month, 0.7–3 s each over HTTP), writes `raw/jrc/point=<id>/month-01..12.webp` + `months.json`; entry-assets runs it, build-site copies the frames; the site shows a month picker with water and cloud bars, opening on the current month. Monsoon months show "usually hidden by cloud" (the recurrence layer can't tell cloud from dry, hence the per-year history). **Not on the data branch yet:** the JRC server went to "temporary unavailability" on 2026-12-22 while it ran (local test frames for 5 points looked right). When `curl -I` on a JRC tile answers 200 again, run `gh workflow run entry-assets.yml --ref main`; until then the live stories show no water map.
- **This-week lines** written and checked for all six stories (workbench af3cb5c); for the three live stories they need Piotr's approve + publish to go live. Re-verifying flagged other old sentences again (Kuttanad's visitor lines, five Salt Lake body sentences, Sri Lanka "what you'll see", Inle opening + one reader answer, Mohenjo-daro one reader answer): all three live drafts are status edited, not verified.

## Next steps

1. Piotr reviews on the workbench PRs #1–#15 (6 stories, 9 notes; labels `approved` / `needs changes`, loop above). Then: publish the approved (after asking), fix and re-push the rest. Before Inle, Mohenjo-daro and Hulhumalé go live, run `atlas places <slug>` for their map pins (none yet) so pins show up on their PRs.
2. Piotr triages the 606 cards (`atlas triage`), then `atlas story` for each kept card.
3. Run entry-assets once JRC is back (above), check the water maps on the live site.
4. Update the explainer Claude Doc (https://claude.ai/artifact/8VywQDtyhdqzpfLf5Poy6a) to v6; it still describes the dig pipeline.

## Site UX list (still open)

- Charts beside the paragraph with a linking line; satellite panel names the place, scale bar; river panel names the river.
- A hand-made SVG diagram per science note; desktop hover on a note highlights its sentence.
- Captain Bhery, Goltala and houses-on-pillars have no geocode or photo yet (not in Wikidata/OSM by those names); Kulti and Kala Wewa pins sit 25–40 km out and zoom the map out.

## Open items

- Figures (key-figure tiles) are not yet checked by code against their claims.
- Some stored quotes start or end mid-word ("he ancient system…", "representativ"): the read step cuts passages; now visible in the source cards.
- Site: inline "No source yet" boxes; photo picking is by hand for now (no pipeline step).
- Piotr's call, still open: purge commit 80eb66a (it briefly held the Salt Lake draft) from public history with a force-push, or leave it.
- Unused DB tables from the removed dig (`subquestions`, `dossiers`; `chunks` and `claims` are still used, one row per checked claim) stay in the schema; drop them in a migration only if they get in the way.

## Plan changes not yet in the plan text (`docs/plan.md`)

- Story pipeline v6 as above replaces the dig (expand, chunk, extract, consolidate, dossier) and the local draft. Claude Code (subscription) writes; local models read.
- Text licence CC BY-NC-SA 4.0. Gold entry drafts live in the workbench, not `evals/gold/`.
- Alerts go to Slack `#ntf` (Apprise `APPRISE_URLS`), not ntfy or a phone; healthchecks.io alerts there too.
- River points are set by hand and must pass the 3× HydroRIVERS ratio [C40]. GloFAS from 1997 (climatology 1997–2021).
- ERA5 recent window 400 days. `entry-assets` caps new points per run (4). SPARQL: QLever first. Wikipedia cited by `oldid`.
- Discovery: Wikidata places with coordinates outside HydroBASINS and > 20 km from the sea are `out_of_area`.
- Story maps load as they scroll near (Piotr 2026-12-20), not on tap.
- Legacy-font PDF paragraphs (> 15% Latin-1 symbols) are dropped at fetch.

## Facts a new session needs

- Laptop CLI: `uv run python -m atlas <cmd>` (Mac quirk, see CLAUDE.md). Scripts that import `atlas`: `env -u VIRTUAL_ENV PYTHONPATH=$PWD uv run python -B …`. `atlas-data` locally: `uv run python -c "import sys; from atlas.data_cli import app; sys.argv=['atlas-data', ...]; app()"`.
- Before every push: `uv run ruff check . && uv run ruff format --check . && uv run pytest -q` (228 tests), plus the dbt CI build when dbt changes.
- `ATLAS_DATA_DIR` points every command at another data folder (DB, workbench, caches): use a copy for experiments.
- The local DuckDB is locked while a pipeline command runs; read it with `duckdb.connect(path, read_only=True)` only when nothing writes. Don't commit code or config a running chain will reach (steps import modules lazily; settings are cached from process start).
- Long runs: `nohup caffeinate -i … > data/logs/<name>.log 2>&1 &`. Lid-close pauses them.
- Laptop: M4 Air 32 GB; Ollama models gemma4:26b, bge-m3. `OPENALEX_API_KEY` is in `~/.zshrc` (never read or print it).
- Setup done by Piotr: healthchecks.io (4 checks), Slack app to `#ntf`, project email atlasofwhyhq@gmail.com, issue #4 pinned. 4-week unattended clock 2026-12-12 → 2027-01-09 (heartbeat comments on issue #4).
- Site: `npx astro check` in `site/` (Node 24 via asdf), `ASTRO_TELEMETRY_DISABLED=1`; preview with data: see the archive (Step 2/11 detail).
- Plan master: Claude Doc https://claude.ai/artifact/11Cqh3EmNgzPRTfVoC5Epw, mirrored in `docs/plan.md`; check it for new comments before a new step.
