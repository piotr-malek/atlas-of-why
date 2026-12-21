# Handoff

Last updated: 2026-12-21 (afternoon). Read this first. History and older detail are in `docs/handoff_archive.md`, which you rarely need.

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

`cost_usd` is now logged per call in `runs` (migration 004): `SELECT step, sum(cost_usd) FROM runs WHERE … GROUP BY 1`. `atlas gaps <slug> [--url U …]` runs the gaps step alone, with extra pages to read. Repeats are only listed for the editor (auto-fixing them cut hooks in all four test runs). `config/settings.toml` `[read] blocked_hosts` (airial.travel) and `[gaps]` hold the thresholds. Pages that refuse bots (MDPI, unipi.it, ekwma.wb.gov.in) come back "not fetchable": a human must read those.

Outputs, all in the workbench: `plans/`, `research/<qid>.json` (pages, kept and rejected claims), `drafts/<slug>.md`, `notes/`, `reviews/`, `verify/<slug>-<hash>.md|json`, `overrides/<slug>.yaml` (accepted sentences). Then Piotr edits, `atlas lint`, `atlas verify`, `atlas approve`, and (only after asking) `atlas publish`.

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

## Notes experiment (2026-12-21, unfinished)

Notes were verified but never repaired: the 8 recent notes have 6–11 open sentences each. Experiment in a cloned data dir `data/exp-notes` (script `/private/tmp/claude-501/s/932781654807/scratchpad/notes_exp.py`, log `data/logs/notes-exp.log`, outputs `data/exp-notes/exp-out/{old,new}/` + `summary.json`).
- **Repairing old notes works:** supported sentences before → after: deforestation 3/14 → 10/10, floating-mats 7/15 → 11/11, lake-water-balance 6/13 → 11/11, coral-reefs 3/13 → 9/9, dredging-clouds 4/15 → 10/11, how-dredgers 6/16 → 9/11, river-avulsion 11/20 → 18/18, salt-crystals 12/18 → 15/16; $0.07–0.18 per note.
- **New gemma method (prompts v1):** better supported before repair (Inle 18/26, 17/19, 14/23; Hulhumalé 17/21, 14/25), and after repair 19–22 of ~23. But the prose was worse: a collage of other places, headings, over 250 words, the wrong mechanism (hyacinth rafts for Inle's peat mats). notes_write v2 / notes_find v2 (story_form, one example place, no headings) and the 40-claim cap fix that on paper: **not yet tested.**
- **Part 2 done 2026-12-21 19:20** (script `/private/tmp/claude-501/s/650816299479/scratchpad/notes_exp2.py`, log `data/logs/notes-exp2.log`, outputs `exp-out/v2/` (note + `.repaired.md`), `exp-out/old-rerun/`, `exp-out/summary2.json`). v2 prompts + 40-claim cap, gemma path, 8 notes on Inle, Mohenjo-daro, Hulhumalé: write $0.17–0.28 per story (find + write), supported before repair 8–17 of ~21, after 18–21 (7 open sentences in all, 3 of them in dredging-plumes), repair + verify $0.13–0.23 per note; 218–261 words before repair, 222–302 after. Prose fixed vs v1: no headings, the right mechanism (peat mats), at most one example place. Old Sonnet path rerun on Inle: $0.236 for three notes (5–6 claims each), 185–199 words, the smoothest prose, but part 1 measured only 3–12 of 13–20 sentences backed before repair.
- **Found:** repair puts places back: the lake note's general "40–60 cm" became "at Paiku Co" three times (302 words). A notes rule in repair ("drop a place-specific number, don't name the place") would fix it: not done.
- **Cost per Inle note set:** old ≈ $0.24 + ~$0.30 repair; v2 ≈ $0.26 + $0.51 repair (longer notes). Gemma is not cheaper, it is better grounded.
- **Decided (Piotr, 2026-12-21 evening):** gemma v2 only. Done in 87cf0ee: `notes.fetched`, `prompts/notes.md` and `[notes] reader` removed; repair v5 keeps a note general instead of naming the place. **In progress:** the 8 real notes of Inle, Mohenjo-daro, Hulhumalé written again. Phase A (`/private/tmp/claude-501/s/650816299479/scratchpad/notes_real_a.py`, log `data/logs/notes-real-a.log`, result `data/logs/notes-real-a.json` with old and new links) unlinks the old notes, drops their entries, runs `write_notes`; DB backup `data/atlas.duckdb.bak-2026-12-21-notes`. Phase B (by hand): put each new note's link back on the old anchor (Inle's overrides e0fe8208507c and f1ba40fe8a72 rest on the lake note's link: carry them to the new sentence keys), keep and repair an old note no new one covers, `gaps.close` each note, re-verify the three stories, delete replaced note files in the workbench, commit.

## Next steps

1. Piotr reviews the three new drafts (Inle, Mohenjo-daro, Hulhumalé), Salt Lake's edited visitor block and the three live stories; corrections go into the workbench drafts, then `atlas verify`, `atlas approve`, `atlas publish <slug>` (it republishes the linked notes too).
2. Piotr triages the 606 cards (`atlas triage`), then `atlas story` for each kept card.
3. Update the explainer Claude Doc (https://claude.ai/artifact/8VywQDtyhdqzpfLf5Poy6a) to v6; it still describes the dig pipeline.

## Site UX list (Piotr + two agent reviews of salt-lake, 2026-12-20)

In order. Groups 1–2 done 2026-12-20 (e9139d1, c227d2a, 3382af3, bf17f01): map worker fixed (maplibre 6 needs `setWorkerUrl`; overlay layer id clashed with the style's `water`), legend below the map; notice bullets get footnotes at publish; one popover marker per sentence, repeated markers dropped, no footnote list, one sources list at the end (story + notes, 3 most-quoted shown); `config/source_titles.yaml` for readable titles. Astro 7's markdown processor (satteri) ignores `rehypePlugins`, so `site/src/cites.ts` rewrites each entry's `rendered.html` in the page.
3. Done 2026-12-20: hero photos (Commons picks in `site/src/photos.json`, files in `site/public/photos/`, kept out of the story files so their text hash and approval stay put; Piotr may swap any); the map loads as it scrolls near (no click); open questions are one list + one "Send a source" button with a question picker that fills the email. **Next session, first: a "Where it is" map near the top** (agent 2's point, Piotr 2026-12-20): city context from the basemap; the Ramsar boundary (OSM or the Ramsar record, not yet checked); numbered pins for every place the story names (Salt Lake, Dhapa, Bantala, Bamanghata, Kulti, Captain Bhery, Nalban, Goltala), pin shows its sentence and jumps there, place names in the text highlight their pin; visitor layer only from sources (Wikivoyage) plus nearest metro/rail from OSM. Then a pipeline step: code collects place names from the draft, geocodes them (Wikidata/OSM, free) into a `places:` list Piotr checks at review (a Sonnet call ~1¢/story only if code can't find the names; ask first). Still open in this group: location line "East Kolkata Wetlands · West Bengal, India" with an "Open in Maps" link; photos in the bheris paragraph and notice bullets.
4. "Now / visiting" block: river this week, best season, what to see where (practical facts need new research: Piotr's call).
5. Charts beside the paragraph they explain with a linking line; satellite panel names the place (not "the pin"), pin, scale bar, labels; river panel names the river; wet vs dry month satellite comparison.
6. A diagram per science note (hand-made SVG); desktop: hover a note highlights its sentence; phone: note under its paragraph.
7. Open questions: recolour the red "Not yet answered" tab (the one-button picker is done).
8. Next-story cards before the sources; sticky side column on desktop.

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
