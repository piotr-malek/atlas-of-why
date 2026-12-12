# Atlas of Why: the v1 plan

Dec 12, 2026 · @Pedro

This is the single reference for building v1: what the product is, why each part exists, how every piece of logic works, and the order we build it in. It replaces the brief (v0.3, "Why Here") wherever the two differ. Every change from the brief is listed in section 2 with its reason, so you can veto any of them.

Contents:

1. The product
2. Changes from the brief
3. System overview
4. Content logic
5. Data platform (cloud)
6. Discovery and scoring
7. Laptop pipeline
8. Data model
9. The reader site
10. Your modules and how we work
11. Build order, step by step
12. One-time setup vs what runs on its own
13. Evals and definition of done
14. Risks and things to check at build time
15. Decisions adopted (veto any)

## 1. The product

### In one sentence

Atlas of Why publishes short, sourced stories that start from something a visitor can see in Asia (a lake, a canal, stilts, a street grid) and explain it through the land, the water and the people who adapted to them.

### Who reads it, and what each reader gets

| Reader | Moment | What they need | What answers it |
| --- | --- | --- | --- |
| Traveler on the spot | Standing at the place, on a phone, often on a weak connection | "What am I looking at and why?" in under 6 minutes | Opening scene, the 4 story sections, the "Notice" box, "Where to stand" points, a page that loads fast |
| Traveler before a trip | Planning, desktop or phone | What to look for, when it looks best, who to go with | "When to see it" line, "The year here" panel, "Go with locals" |
| Armchair traveler | At home | A good read, and the next one | Threads (deeper, wider, upstream/downstream), twins across Asia and beyond, force pages |
| Guide, teacher, student (later) | Preparing material | Facts they can trust and reuse | Numbered sources, archived links, CC BY-SA text, public claims files |

### What makes it different

- Guidebooks say what to see; Wikipedia gives facts by topic; Atlas Obscura covers the odd; AI chat answers only what you think to ask. Atlas of Why explains the ordinary view in front of you, pinned to the spot.
- Causal layers (land and water → people → change), not fact lists.
- Every factual sentence traces to a quote in a source. Local-language sources are brought into English and credited.
- Human-edited and transparent about the tooling. As unchecked AI travel text fills the web, this is what becomes scarce.
- Live data next to the story: the year of the river, the monsoon, the latest satellite view. A reader at Kuttanad in December sees how full the fields are this week compared with a typical December.

### What one entry looks like (phone)

```
 Why do Kuttanad's rice fields lie below the lake?          <- title: the question, names the place
 Farmers here grow rice up to 2 m below sea level, behind    <- dek, <= 30 words
 walls of mud they built themselves.
 [hero photo, Commons, credit + license]
 [mini-map: pin, water-seasonality overlay, "Where to stand" points]   <- loads on tap
 Opening (the scene from the spot)
 Land and water / People / Change
 ┌ When to see it ───────────────────────────────────────┐  <- templated from data
 │ Rains: Jun–Sep (peak Jul) · fields flooded: Jul–Oct    │
 └────────────────────────────────────────────────────────┘
 ┌ The year here ─────────────────────────────────────────┐
 │ rain bars by month · river's typical year + this week  │  <- SVG drawn at build time
 │ "Running high for mid-December, falling (week of 7 Dec)"│
 └────────────────────────────────────────────────────────┘
 ┌ Seen from space ───────────────────────────────────────┐
 │ latest clear image (date) · open water by month         │
 └────────────────────────────────────────────────────────┘
 When you're there, notice (3–5 bullets)
 Threads: deeper · wider · upstream/downstream · twins
 Go with locals (only verified, only if travel advice allows)
 Sources [1]…[n] with archived copies
 Corrections log · last verified · "Suggest a correction" (email, no account)
```

### What v1 is

Season 1, "Living with Water": monsoon deltas, backwaters and shores of the Indian Ocean side (Pakistan to the Andaman coast). 10 published entries (3 gold + 7 pipeline-assisted), data panels on every water entry, a map, season / half / basin / force pages, RSS, an About page. The data jobs run for 4 weeks without you touching them.

The 3 gold entries (Salt Lake, Kuttanad, Sri Lanka tanks) are researched and written by Claude and reviewed by you. They set the style, serve as the drafting example and are the truth set for the evals. The 7 pipeline-assisted entries go through the local pipeline (triage → dig → draft → your edit → verify → approve) and show it can produce entries to the same standard. v1 is reviewed once all 10 are live.

### What you get out of it

- A way to keep learning geography and history after trips.
- Data-engineering practice you can show in interviews: scheduled ingestion from free APIs, incremental loads, dbt with tests and freshness, monitoring, on a public repo with published dbt docs.
- Python practice in the modules you write yourself (section 10).
- Local-LLM practice on the M4 Air.

## 2. Changes from the brief

Each change says what changed and why. Numbers are referenced elsewhere as [C1], [C2]...

### Names and people

- **[C1] Name: Atlas of Why.** Repo `piotr-malek/atlas-of-why` (public), folder `~/Documents/Code/projects/atlas_of_why` (its own git repo inside the projects workspace), Python package `atlas`, CLIs `atlas` (laptop) and `atlas-data` (Actions). Neither name clashes with anything installed on your Mac. Tagline kept: "The geography behind the places you visit."
- **[C2] You write three areas** (API extractors, dbt models, the LLM steps extract / consolidate / verify); Claude writes the rest. Section 10 explains the task format.
- **[C3] The repo follows your global comment rule.** The brief asked for comments on non-obvious choices "to learn from". Explanations go in the task issues, review notes and commit messages instead; code comments only state facts from outside the file.

### GitHub behaviour the brief got wrong

- **[C4] Pushes made with `GITHUB_TOKEN` don't start other workflows.** "Build the site on push to the data branch" would never fire. Each data workflow ends with `gh workflow run build-site.yml`; manual dispatch is allowed with the token.
- **[C5] The Actions cache drops entries unused for 7 days.** It can't hold durable state (the 1984–now river backfill, quarterly discovery). Durable raw data lives on the `data` branch as Parquet, split so files rarely change (see 5.3). The cache only holds inputs that can be downloaded again.
- **[C6] A heartbeat can't revive itself.** If GitHub disables scheduled workflows after 60 days without repository activity, the heartbeat is disabled too. Fix: each week the heartbeat re-enables every workflow through the API. If the last commit on `main` is older than 45 days, it also commits an updated `STATUS.md` (a freshness table, useful on its own), because a real commit is the documented way to count as activity. GitHub's warning email is the backstop.
- **[C7] Satellite images don't go into git.** Weekly images would add ~100 MB a year of history. They go to one rolling GitHub Release (`space-latest`) whose assets are replaced weekly. Big static geodata (basins) is a versioned release asset (`hydro-v1`). Git keeps only small tables.
- **[C8] Concurrent pushes to the data branch.** Two workflows can finish together. Each one writes only its own paths and pushes with fetch → rebase → push, retried up to 5 times.

### Brief contradictions resolved

- **[C9]** The river-pulse example runs 3 times a week, but the cadence rule says weekly at most. Only `weekly-refresh.yml` exists.
- **[C10]** Freshness: the examples say 4 / 2 / 40 days and warn at 3, error at 5 days. Adopted: the 10 / 10 / 100-day targets, warn at 8 days, error at 10 (100 for hotspots).
- **[C11]** `season_fit` is defined twice. Adopted: the geography-first version (section 6), with system membership rules written in the season file.
- **[C12]** dbt incremental models are useless when the DuckDB file is rebuilt each run. Incrementality lives in the extractors (fetch only missing days; change detection on sources). dbt models are plain tables over Parquet. You still practise incremental loads, in Python.
- **[C13]** "No accounts needed for readers" conflicted with "corrections via GitHub issue" (GitHub needs an account). The primary link is a `mailto:` to the project email; a GitHub issue template is the secondary link.
- **[C14]** Slack is gone everywhere. Alerts go to GitHub issues as the record, with ntfy pushes to your phone and healthchecks.io for missed runs (section 5.6).

### External facts that changed since the brief

- **[C15] OpenAlex now requires a free API key** (since 13 Feb 2026). The `mailto` polite pool is retired. You create a free OpenAlex account; the key lives in a laptop env var. OpenAlex is only used on the laptop, so no Actions secret.
- **[C16] Contact details:** the User-Agent is `AtlasOfWhy/0.1 (+https://github.com/piotr-malek/atlas-of-why)`, which Wikimedia accepts. The new project email is used for the corrections `mailto` and the accounts the project needs (OpenAlex). It is never committed except where the site shows it on purpose.
- **[C17] Models checked:** `gemma4:26b` is in the official Ollama library (Q4_K_M, ~17–18 GB, 256K context). An official multi-token-prediction variant `gemma4:26b-a4b-it-mtp-q4_K_M` may be faster; we benchmark both in step 4. For embeddings, bge-m3 is compared with `qwen3-embedding:0.6b` (also 1024 dims) on the gold sources, and the better one is kept.
- **[C18] JRC water data is easy to get:** v4 seasonality tiles are ~12–14 MB GeoTIFFs on the JRC open-data server, so we download only the tiles that cover entries. No Earth Engine account needed.
- **[C19] HydroBASINS already stores each basin's outlet** (`MAIN_BAS`) and an inland flag (`ENDO`). No graph walk is needed to find the outlet; the `NEXT_DOWN` walk stays as a dbt test that has to agree with `MAIN_BAS`.

### Logic improvements

- **[C20] Drafts never enter the public repo.** In the brief, drafts sat in `site/src/content/stories/` with `status: draft`. In a public repo that publishes unverified text. Drafts, dossiers, triage decisions and verify reports live in a **private companion repo** `atlas-of-why-workbench`, cloned into `data/workbench/` (git-ignored). `atlas backup` commits and pushes it. Bonus: git keeps the model's draft next to your edited version, and that diff is the best evidence for tuning the draft prompt.
- **[C21] Points are registered before drafting, not at publish.** A public `config/points.yaml` lists each entry-to-be's coordinates (pin, river point, satellite area, viewpoints). It is added when a dossier is created and pushed by `atlas sync`. The data panels then exist before you draft, so the draft can cite data facts (C22). At publish, the panels are already there.
- **[C22] Data facts are citable.** Marts produce template sentences with numbers ("July is the wettest month, with about 310 mm on average (ERA5, 1991–2020)"), each with a dataset source. The draft cites them like claims (`[c:d.kuttanad.rain_peak]`). Numbers about rain and rivers then come from data, never from the model.
- **[C23] "When to see it" line.** A templated, evergreen line built from the climate normals, river climatology and monthly satellite water ("Rains Jun–Sep; river highest Aug; most open water Sep–Nov"). It helps the trip planner, while "This week" only helps someone going now. No new data source.
- **[C24] "Where to stand" viewpoints.** 0–3 public viewpoints per entry, each with one line on what you see from there, shown on the mini-map with a directions link. Only public places, so the pin policy still holds.
- **[C25] Source watch checks quotes, not revisions.** Wikipedia pages change almost weekly (bots, typo fixes), so flagging every revision would bury you in alerts. The weekly job re-fetches each cited source and checks that each cited quote is still there. Quote present → update "last verified". Quote gone or page dead → issue + entry marked re-verify. It needs the published claims, so publish writes a public `claims/<slug>.json` per entry. That also gives the brief's later "open dataset of claims" for free.
- **[C26] lang_gap corrected for bytes and verbosity.** MediaWiki's page length is in bytes. Bengali, Malayalam, Sinhala and Thai use about 3 bytes per character, so raw byte ratios would make every Indic article look "longer than English". Each language's ratio is now divided by that language's median ratio across all hotspots (formula in section 6). lang_gap then means "longer than this language's articles usually are, relative to English".
- **[C27] Percentile ranks instead of z-scores.** Signals become percentile ranks within the country (0–1). They are bounded, robust to heavy-tailed pageviews and comparable with the 0/1 flags. base_score then lies in 0–1 and needs no further normalising.
- **[C28] Question score rewards variety.** The brief counted visibility twice (inside season_score and again in score). It is replaced by **novelty** = 1 − the highest cosine similarity to questions you already kept. The queue re-ranks as you triage, so ten near-identical Sundarbans cards don't line up. Triage also rotates across systems (no more than 2 cards in a row from one system).
- **[C29] Place kinds from Wikidata.** "Has coordinates and 8+ sitelinks" also catches airports, universities, stadiums and companies. Claude maps the ~300 most frequent `instance of` (P31) values to kinds (settlement, water body, landform, heritage, protected area, religious site, market, infrastructure, institution, other) in `config/place_kinds.yaml`, and some kinds are excluded from seasons. This is a one-off judgment task done while Claude is available.
- **[C30] Wikipedia sources found through the Wikidata graph, not guessed by the model.** Small models invent article titles. `gather` follows the hotspot's Wikidata links (body of water P206, terrain feature P706, part of P361, admin area P131, drainage basin P4614) to real articles in English and the local languages. Titles the model suggests are kept only if Wikipedia's search confirms them.
- **[C31] Follow Wikipedia's references.** Without this, almost every claim would rest on Wikipedia alone and come out `single_source`. `gather` also fetches the open-web references cited in those articles (government pages, Ramsar, press, papers), extracts their text with trafilatura and respects robots.txt. Domain rules in `config/source_families.yaml` decide their family (official, scholarly, press...).
- **[C32] Quote matching that survives small-model sloppiness.** After Unicode normalisation (NFKC, quotes, dashes, whitespace, case), an exact substring match passes. Otherwise a fuzzy partial match of at least 95 passes only if every number in the quote appears unchanged. The stored quote is the source's own text span, never the model's version. Every rejection is logged.
- **[C33] A deterministic `lint` before `verify`.** In code, with no LLM: template order, word counts per section, banned phrases, title ≤ 90 characters and naming the place, every claim ID exists, no `[[NEED]]` left, sentences without markers listed. Cheap checks first.
- **[C34] Approval is tied to the text.** Approving stores the entry's content hash; changing the file afterwards drops it back to `edited`. `verified` means a verify report exists for the current hash with no unsupported sentence left without a written override.
- **[C35] Twins can point outside the atlas.** A twin can be another entry, or a place elsewhere (e.g. Żuławy Wiślane in the Vistula delta) with a Wikipedia link and its own cited claim. The pipeline suggests internal twins; you add external ones by hand.
- **[C36] Embedded assumptions become sub-questions.** Every `embedded_assumption` on a card ("stilts are several metres tall") becomes a sub-question in `expand`. If the dig contradicts it, the dossier says so and the draft rewords the question.
- **[C37] Light pages for weak connections.** Charts are SVG drawn at build time (no chart JavaScript). The map library loads only when the reader taps the mini-map. Images are responsive. Target: entry page under 300 KB before the map. Also: schema.org Article + Place markup, a sitemap, and a share image per entry. Titles are questions that name the place, which is how people search.
- **[C38] Corrections are visible.** Frontmatter `corrections: [{date, note}]` is shown as a log at the bottom of the entry.
- **[C39] Laptop batches are grouped by model.** All embedding work runs first, then all chat-model work, so Ollama doesn't swap 18 GB models back and forth. The draft step gets `num_ctx` 16384, because the gold example plus the dossier don't fit in 12288.
- **[C40] A check that the river is the right one.** HydroRIVERS carries a long-term average discharge per river reach. A dbt test checks that GloFAS's mean discharge at each river point is within 3× of the nearest large HydroRIVERS reach. A miss means the API probably picked the wrong river. This runs alongside the brief's pulse_physics eval.
- **[C41] Seen from space has history at launch.** When a point is added, the job backfills the best clear scene per month since 2019. The water-by-month line starts full, and "this December vs a typical December" works from day one.
- **[C42] The wet-season start is computed.** "Rain since the season began" starts the month after the driest month in the normals. This handles Sri Lanka's dry zone (main rains from October) and Kerala (from June) without hand configuration.
- **[C43] The triage card loses the "year here" sparkline.** It would need 30-year climate pulls for 300 hotspots, which is heavy on Open-Meteo's free quota, and it doesn't help you keep or skip a card.
- **[C44] Portfolio-ready.** The README has an architecture diagram, the dbt docs site is published to Pages at `/dbt/`, and `STATUS.md` shows freshness. Hiring managers for analytics-engineering roles can see the data platform working.
- **[C45] `docs/handoff.md` in the repo** is updated in place after every step (current state, next step, open issues), so any session or agent can pick up.

## 3. System overview

### Three places things run

```
 LAPTOP (when you feel like it)          GITHUB ACTIONS (unattended)            READERS
 ─────────────────────────────          ─────────────────────────────          ───────
 atlas sync  ◄──── marts (Parquet) ───── data branch ◄── extract → dbt → test
             ───── config/points.yaml ─► main ──► entry-assets (backfills)
 questions, triage, dig, draft (LLM)                weekly-refresh, seen-from-space,
 you: triage, edit, approve                         source-watch, discovery (quarterly),
 atlas publish ── entries + claims ───► main ──► build-site ──► GitHub Pages ──► phone
 atlas backup ─► workbench (private)              heartbeat → issues → your email
```

### Where each piece of state lives

| State | Lives in | Public? | If lost |
| --- | --- | --- | --- |
| Code, config, prompts, evals | `main` | yes | GitHub |
| Published entries, `claims/<slug>.json` | `main` (`site/src/content/`) | yes | GitHub |
| `config/points.yaml` | `main` | yes (coordinates only) | GitHub |
| Raw API data, marts, `freshness.json` | `data` branch | yes | GitHub |
| Basins, rivers (big static geo) | Release `hydro-v1` | yes | rebuild with static-geo |
| Latest satellite images | Release `space-latest` | yes | next weekly run |
| Drafts, dossiers, triage, link decisions, overrides, verify reports | workbench repo | private | GitHub private |
| Working DB (hotspots, questions, chunks, claims, embeddings, runs) | `data/atlas.duckdb` | laptop | rebuilt from sync + workbench + reruns |
| HTTP caches, downloaded tiles | `data/cache/`, Actions cache | — | disposable |

### Principles kept from the brief

Local-first LLMs; zero recurring cost; the model is never a source of facts; idempotent, resumable steps (each run keyed on step + entity + input hash + prompt version + model); config over code; every dataset must change something a reader sees or a decision the pipeline makes; weekly cadence at most; nothing publishes without your approval.

## 4. Content logic

### Forces

20 forces in `config/forces.yaml`, drafted by Claude in step 1 (the brief's own list was never saved to a file), each tagged with its causal layer (land and water, people, change). Every hotspot, question and entry has 1–3 forces. Twins must share at least one force. Force pages list every entry with that force across Asia.

### Halves (where the water goes)

- **indian_ocean:** land that drains to or faces the Indian Ocean (Indus, Ganges-Brahmaputra, Irrawaddy, Salween, Sri Lanka, Maldives, the Andaman coast, west Sumatra, south Java).
- **pacific:** the Mekong, Chao Phraya, Red, Pearl, Yangtze and Yellow basins, the Philippines, Taiwan, Japan, Korea, most of north and east Indonesia.
- **inland:** basins with no outlet (Tarim, much of the Tibetan Plateau).
- **How it's computed** (step 13):
  1. Find the HydroBASINS level-12 polygon that contains the point.
  2. If its `ENDO` is 1 or 2, the half is inland.
  3. Otherwise take `MAIN_BAS` (the outlet polygon) and find the nearest Natural Earth marine polygon to that outlet.
  4. Look the sea up in `config/seas.yaml` (sea → half).
  5. Points on the coast use the sea nearest the point.
- **Edge cases** in `seas.yaml`, following the IHO limits: Malacca Strait, Andaman Sea and Timor Sea → indian_ocean; Gulf of Thailand, Java Sea, South China Sea → pacific. The `halves_check` eval tests 50 points near the divide.

### Seasons and systems

A season is a set of geographic systems inside a half. Each system in `config/seasons/s01.yaml` has an explicit membership rule, so season_fit is computed, not guessed:

```yaml
systems:
  - id: ganges_brahmaputra
    countries: [IN, BD]
    match: {main_basins_of: [Kolkata, Sundarbans, Sirajganj]}   # resolved to MAIN_BAS ids at build
  - id: kerala_backwaters
    countries: [IN]
    match: {bbox: [76.2, 9.0, 76.6, 10.1], seas: [Laccadive Sea]}
  - id: sri_lanka_tanks
    countries: [LK]
    match: {bbox: [79.8, 7.5, 81.5, 9.0]}                         # dry zone; tune in step 13
  - id: andaman_coast
    countries: [TH, MY]
    match: {seas: [Andaman Sea, Malacca Strait], max_km_from_coast: 30}
```

Season 1's 7 systems: Indus, Ganges-Brahmaputra, Kerala backwaters, Sri Lanka tanks, Maldives atolls, Irrawaddy-Salween (Inle; advisory check, may be skipped), Andaman coast. Season 2 (Pacific deltas) comes after v1.

### The entry lifecycle

```
 hotspot ─► question card ─► triage: keep ─► dig ─► dossier ─► draft ─► you edit
   ─► lint ─► verify ─► you approve ─► publish ─► live ─► source-watch flags ─► re-verify
```

Entry status, stored in the workbench, with a hash on each transition:

| Status | Means | Gets there by |
| --- | --- | --- |
| draft | model output, untouched | `atlas draft` |
| edited | content differs from the draft or from the last approved hash | any change to the file |
| verified | a verify report exists for the current hash; every unsupported sentence is fixed or has a written override | `atlas verify` |
| approved | you approved this exact hash, after reading any high-sensitivity note | `atlas approve` |
| published | copied to the site, pushed | `atlas publish` |
| re-verify | a cited quote disappeared from its source | source-watch, picked up by `atlas sync` |

### Entry template

The brief's template is kept, with these additions:

- `viewpoints` [C24]
- `corrections` [C38]
- "When to see it" [C23]
- the title must name the place

Lengths: body 600–1,100 words; opening 60–120; land and water 150–300; people 150–300; change 80–200; notice 3–5 bullets.

### Claims, data facts, citations

- A **claim** is one fact in plain English plus the exact source span that supports it.
- A **claim group** is claims about the same point; its status is computed in code:
  - **solid:** at least 2 source families, or at least one scholarly or official source
  - **conflicting:** the sources disagree
  - **single_source:** neither of the above
- A **data fact** [C22] is a templated sentence from a mart with a dataset source.
- Drafts cite `[c:g12,g15]` or `[c:d.<point>.<fact>]`. Publish turns these into numbered footnotes. A group cited once can show several sources.

### Sensitivity, naming, travel advice

These follow the brief's policy as written:

- Hard history appears only as cause, in 1–2 sourced sentences.
- No poverty framing.
- Use English Wikipedia names, with `disputed: true` and a neutral one-liner where it matters.
- High sensitivity requires your read before approval.
- `atlas advice COUNTRY` stores GOV.UK's `alert_status` and summary with a date. Places under "advise against all travel" get no "Go with locals" and no travel nudges.

### Licensing

- Text: CC BY-SA 4.0. Code: MIT.
- Images: only PD, CC0, CC BY, CC BY-SA.
- The data panels carry their own attributions (ERA5/GloFAS via Open-Meteo CC BY 4.0; "Contains modified Copernicus Sentinel data"; "Source: EC JRC/Google"; HydroSHEDS; OSM ODbL on maps).
- Quotes from third-party sources in the public claims files are citations and stay outside the site license. The About page says so.

## 5. Data platform (cloud)

### 5.1 Pattern

- **extract:** one Python extractor per source, with a Pydantic contract on the API response. Raw responses are saved as Parquet, partitioned by source and key.
- **transform:** dbt-duckdb, in three layers: staging (typed, deduplicated: latest fetch wins), intermediate, marts. Models are tables [C12].
- **test:** dbt tests, unit tests and source freshness. A failed test blocks that mart's publish only; the site keeps the last good mart and shows its date.
- **publish:** marts go to the `data` branch as JSON (for the site) and Parquet (for the laptop), with `freshness.json` alongside.
- **observe:** `mart_freshness`, the heartbeat and failure issues.

### 5.2 Datasets

| Dataset | Source (account?) | Cadence | Reader sees | Pipeline uses | Writer |
| --- | --- | --- | --- | --- | --- |
| static_hydrography | HydroBASINS L1–12 + HydroRIVERS Asia, Natural Earth marine polygons (no) | once (manual workflow); lookup per new point | basin and half on entries, basin pages, upstream/downstream threads | half and basin for every hotspot; season_fit | Claude |
| surface_water_seasonality | JRC GSW v4 seasonality tiles, 1984–2021 (no) | once per new point | "Water is here about N months a year" + map overlay | visibility signal for water places | Claude |
| climate_year | Open-Meteo Historical (ERA5) (no) | normals once per point; weekly last 90 days | rain bars, temperature range, "rain since the season began: X% of normal", "When to see it" | data facts; pulse_physics | **you** (extractor + dbt) |
| river_pulse | Open-Meteo Flood (GloFAS v4) (no) | backfill 1984→ once per river point; weekly last 60 days + 90-day forecast | river's typical year (p10–p90) + latest week marker; "This week" line | unusual-reading line in the heartbeat; data facts | **you** |
| seen_from_space | Earth Search STAC, Sentinel-2 L2A COGs (no) | backfill since 2019 once; weekly latest | latest clear image with date; open water by month | water data facts; "When to see it" | Claude |
| source_watch | MediaWiki API, HTTP fetch + trafilatura, Wayback availability + Save Page Now (no) | weekly; Wayback save at publish | "last verified" date; archived fallback links | re-verify flags | **you** |
| discovery_refresh | Wikidata Query Service, Wikimedia pageviews, MediaWiki page info (no) | quarterly, matrix by country | nothing directly | `mart_hotspots` for the laptop | **you** (extractors + dbt); Claude (workflow, kinds map) |

Method notes:

- **climate_year:** normals cover 1991–2020, monthly. The wet-season start is computed [C42]. "This week" compares the last 90 days with the normals for the same calendar span.
- **river_pulse:**
  - Climatology covers 1991–2020 by day of year, using a ±7-day window and the p10/p50/p90 percentiles.
  - Store the coordinates the API returns.
  - "This week" is a template that combines the percentile band, the 7-day trend and the 30-day forecast trend.
  - Tests: discharge ≥ 0; the HydroRIVERS ratio test [C40].
- **seen_from_space:**
  - Search scenes covering a 5×5 km area of interest (AOI) and read only the needed window of bands B03, B08, B11 and SCL.
  - Clouds are measured from the SCL band inside the AOI. Skip the scene if less than 70% of the AOI is clear.
  - Water fraction = share of clear pixels with MNDWI > 0. MNDWI separates water from roofs better than NDWI in towns.
  - The image is true colour, saved as WebP.
  - With no clear scene in 14 days, the panel says "no clear view this week (last clear: date)".
- **source_watch** checks quotes [C25]. Wikipedia sources are compared at the current revision's text; other sources by re-fetching and checking for the quote.
- **discovery:** only items whose Wikidata `lastrevid` changed get their details fetched again. lang_gap uses the normalisation in [C26].

### 5.3 The data branch layout

```
data (orphan branch, written only by Actions)
  raw/era5/point=<id>/normals.parquet           # written once
  raw/era5/point=<id>/year=2026.parquet          # rewritten weekly, small
  raw/glofas/point=<id>/history.parquet          # 1984 → backfill date, written once
  raw/glofas/point=<id>/year=2026.parquet        # weekly upsert
  raw/glofas/point=<id>/forecast.parquet         # replaced weekly
  raw/s2/point=<id>/scenes.parquet               # append
  raw/sources/checks.parquet                     # append, pruned to 1 year
  raw/wikidata/country=<ISO2>/hotspots.parquet   # replaced quarterly
  raw/pageviews/country=<ISO2>/<quarter>.parquet
  marts/<mart>.json, marts/<mart>.parquet
  freshness.json
```

Old history files never change, so git growth stays at a few KB per point per week.

### 5.4 Marts

- `mart_entry_climate`: monthly normals, season-to-date % of normal, wet-season start
- `mart_entry_pulse`: current status, year curve, "This week" text
- `mart_entry_space`: latest scene, water by month, typical-for-this-month
- `mart_entry_water_seasonality`
- `mart_entry_facts`: data facts [C22]; "When to see it" text [C23]
- `mart_source_status`: per cited source and quote, last checked / present / gone / archived URL
- `mart_hotspots`: for the laptop
- `mart_freshness`

### 5.5 Workflows

| File | Trigger (UTC) | Timeout | Does |
| --- | --- | --- | --- |
| `ci.yml` | push / PR | 15 | ruff, pytest, `dbt build --target ci` on fixture Parquet, `astro check` + build |
| `build-site.yml` | push to `main` (`site/**`, `config/**`), dispatch | 20 | checks out `main` + `data`; builds Astro + dbt docs; deploys Pages |
| `entry-assets.yml` | push touching `config/points.yaml`, dispatch | 60 | for new or changed points only (by content hash): basin and half, JRC seasonality, ERA5 normals, GloFAS backfill, S2 backfill; dbt; publish; dispatch build |
| `weekly-refresh.yml` | `43 2 * * 3` (Wed) | 45 | ERA5 last 90 days; GloFAS last 60 days + forecast; dbt; publish; dispatch build |
| `seen-from-space.yml` | `37 4 * * 6` (Sat) | 60 | latest clear scene per water point; release assets; dbt; publish; dispatch build |
| `source-watch.yml` | `17 1 * * 1` (Mon) | 30 | quote checks on all published claims; dbt; issues; publish; dispatch build |
| `discovery-refresh.yml` | `7 0 3 1,4,7,10 *` | 300 | matrix by country (max-parallel 8), then a merge job: dbt `mart_hotspots`; publish |
| `static-geo.yml` | dispatch | 120 | download HydroBASINS/HydroRIVERS, clip to scope, slim columns, upload release `hydro-v1` |
| `heartbeat.yml` | `21 7 * * 1` (Mon) | 10 | freshness check; re-enable workflows; `STATUS.md` commit if needed [C6]; weekly comment |

Rules for every workflow:

- Every workflow also has `workflow_dispatch`, a concurrency group, `timeout-minutes` and least-privilege permissions.
- Python dependencies are split into groups (`geo`, `llm`, `site`), so a job installs only what it needs; `uv.lock` is frozen.
- Actions are pinned to major versions, and Dependabot updates them.

### 5.6 Alerts (GitHub issues, ntfy push, healthchecks.io)

- **A workflow fails:** `atlas-data report-failure <workflow>` creates or updates one open issue labelled `workflow-failure` + `<workflow>`. This copies the pattern in `jobradar-eu/.github/workflows/source-health.yml`. The issue closes itself on the next green run.
- **A source changes:** one issue per entry labelled `re-verify`, listing the sources and quotes that disappeared.
- **Every Monday:** the heartbeat comments on the pinned "Weekly heartbeat" issue. The comment has the freshness table, any sources changed, unusual river or water readings at published entries, and the count of workflows re-enabled. GitHub emails you each comment.
- **Laptop runs:** `atlas run` prints a digest and writes `data/workbench/reports/run-YYYY-MM-DD.md`. The digest has counts plus the most surprising new solid claim.
- **Push to your phone (ntfy):** `report-failure` and the heartbeat also send a one-line message with a link to the issue to a private ntfy.sh topic. The topic name is the Actions secret `NTFY_TOPIC`, since on ntfy.sh the name works as the password. Sending goes through Apprise, so moving to Telegram or a self-hosted ntfy later is a config change.
- **Dead-man's switch (healthchecks.io):** every scheduled workflow pings its own check URL (`/start` at the beginning, the plain URL on success, `/fail` on error). A ping that doesn't arrive on schedule alerts you through healthchecks.io's ntfy integration. This catches workflows that silently stop running, including the case [C6] can't revive. The ping URLs are Actions secrets.

### 5.7 Free-tier fit

- Standard runners are unlimited in public repos; estimated use is about 260 minutes a month anyway.
- Pages is free on public repos.
- The cache (10 GB, 7-day eviction) only holds re-downloadable files.
- Open-Meteo's free tier is non-commercial and under 10,000 calls a day; we use dozens per week plus one-off backfills.
- Earth Search has no service guarantee: a failed run keeps last week's image with its date.

## 6. Discovery and scoring

### Funnel (illustrative)

1. Tens of thousands of hotspots across all core countries.
2. After the kinds filter [C29] and season_fit, about 300 Season 1 shortlisted hotspots.
3. Enrichment.
4. 1,000–1,500 questions.
5. About 300 cards after dedupe.
6. You keep 60–100.
7. About 30 dossiers.
8. 10 published.

### Signals (per hotspot)

- `pageviews_pct`: percentile rank within the country of log(12-month English Wikipedia user pageviews).
- `sitelinks_pct`: percentile rank of the sitelink count.
- `has_wikivoyage`, `is_whs`: 0/1.
- `lang_gap` [C26]:
  - For each local language L: r(i,L) = len_L / max(len_en, 1000).
  - k(L) = the median of r over all hotspots that have both articles.
  - lang_gap = clip(log2(max over L of r(i,L) / k(L)), 0, 4).
  - Bot-generated wikis are excluded: ceb and war, plus any language where most articles under 2 KB were created by bots (checked once).
- `lang_gap_pct`: percentile rank of lang_gap.
- `visibility_pct` (shortlist only): percentile rank of the number of distinct whitelisted OSM feature types within 2 km.
- `research_depth` (shortlist only): log of the number of OpenAlex works matching name + country.
- `kind`: from `config/place_kinds.yaml`.

### Formulas (weights in `config/settings.toml`)

```
base_score   = 0.45·pageviews_pct + 0.15·sitelinks_pct + 0.10·has_wikivoyage
             + 0.10·is_whs + 0.20·lang_gap_pct                                  (0–1)
season_fit   = 1.0 if the point matches a system rule; 0.5 if in the half and within 100 km
               of a system; else 0 — plus 0.2·cosine(summary, season theme), capped at 1
season_score = 0.5·base_score + 0.3·season_fit + 0.2·visibility_pct
question     = 0.4·season_score + 0.2·positivity/5 + 0.2·est_depth/5 + 0.2·novelty
novelty      = 1 − max cosine(question, any kept or published question in the season)
```

- Excluded kinds never enter a season: airports, universities, stadiums, companies, hotels, government buildings.
- The questions step drops near-duplicates at cosine ≥ 0.9 within a season, and also against the seed questions and existing entries.
- Triage order: highest score first, never more than 2 cards in a row from one system [C28].
- Every card stores its score components as JSON, so the v2 taste model can train on what you saw at the time.

### Where it runs

- Cloud (quarterly): signals that need only Wikimedia APIs, plus basin, half and kind.
- Laptop (`atlas season s01`): season_fit (it needs embeddings), the shortlist, enrichment (Overpass, Wikivoyage "Understand", Wikipedia leads in English and the best local language, the Commons image with its license), and OpenAlex research_depth.

## 7. Laptop pipeline

Each step is idempotent and resumable. A `runs` row is keyed on (step, entity, input hash), with prompt version, model, duration and token counts. Changing a prompt version marks outputs stale. `atlas status` shows stale counts. Stale outputs are rerun only with `--refresh-stale`, and an edited draft is never overwritten: a regenerated draft is written alongside it.

| Step | Kind | In → out | Key rules | Writer | Runtime (estimate, measure in `runs`) |
| --- | --- | --- | --- | --- | --- |
| sync | data | data branch → local DB; pushes `points.yaml` | git worktree of `data` at `data/datab/`; read Parquet with DuckDB | Claude | seconds |
| season | data + embed | hotspots → shortlist + enrichment | rules in section 6; Overpass one request at a time with backoff | Claude | ~1 h for 300 hotspots |
| questions | LLM | enriched hotspot → 3–5 cards | prompt q-1; hooks only from the context; assumptions listed; dedupe ≥ 0.9 | Claude | ~30 s each, ~2.5 h |
| triage | you | cards → keep / skip / later + note | localhost page, keyboard-first | Claude (app) | — |
| expand | LLM | kept question + region brief → 4–10 sub-questions + OpenAlex queries | assumptions become sub-questions [C36] | Claude | 1 min |
| gather | data | sub-questions → ≤ 25 sources on disk | Wikidata graph [C30], references [C31], Wikivoyage, OpenAlex OA (abstract; full text when CC), Internet Archive full text only for public-domain gazetteers | Claude | 5–10 min |
| chunk_embed | embed | sources → chunks | ~1,200 tokens, 150 overlap, headings kept; keep chunks with cosine ≥ 0.35 to any sub-question; cap 120, best first | Claude | 2 min |
| extract | LLM + code | chunk → claims | prompt x-1; quote matching [C32]; relevance ≥ 2; an English gloss of non-English quotes, labelled machine translation | **you** | ~20 s/chunk, under 45 min/question |
| consolidate | embed + LLM + code | claims → groups | cluster at cosine ≥ 0.85; LLM judges clusters with more than one claim; status rule in code | **you** | 5 min |
| dossier | LLM | groups → dossier md + json | every point cites groups; 2–3 angles; gaps; up to 5 follow-ups (depth ≤ 2); adds the point to `points.yaml` [C21] | Claude | 2 min |
| twins | embed + LLM | dossier vs others → suggested links | candidates: top 10 by cosine that share a force and are a different hotspot; external twins added by hand [C35] | Claude | 2 min |
| draft | LLM | dossier + angle + gold example + data facts → draft | `num_ctx` 16384 [C39]; `[[NEED: …]]` for missing facts | Claude | 3 min |
| edit | you | in Cursor or Obsidian, inside the workbench | claim markers stay | — | — |
| lint | code | entry → problems list | [C33] | Claude | instant |
| verify | LLM | each sentence + its cited claims → report | prompt v-1; strict on numbers and causal words; uncited factual sentences are unsupported | **you** | ~5 s/sentence |
| approve | you | report + flags → approved hash | [C34] | Claude | — |
| publish | build | approved entries → site + claims JSON + Wayback saves → commit, push | claim IDs → numbered footnotes; sources with license and date accessed | Claude | 1 min |
| backup | git | workbench → private repo | after every `atlas run` and publish | Claude | seconds |

Run order inside `atlas run`:

1. sync
2. embedding-model work
3. chat-model work
4. digest
5. backup

Run long batches plugged in, ideally overnight, with heavy apps closed: `caffeinate -i atlas run`. Pulling the Ollama models is part of the one-time setup.

### Models

- **Chat:** `gemma4:26b` (official Ollama library). It is benchmarked in step 4 against the MTP variant and, if memory allows, `qwen3.6:35b`.
- **Embeddings:** bge-m3 vs `qwen3-embedding:0.6b`, both 1024 dims; pick by recall on the gold sources.
- **Never required:** cloud models. A per-step override is possible in settings, and only with your approval and a cost estimate.

## 8. Data model

The brief's tables are kept (`countries`, `forces`, `seasons`, `hotspots`, `hotspot_season`, `questions`, `triage`, `subquestions`, `sources`, `chunks`, `claims`, `claim_groups`, `dossiers`, `links`, `entries`, `verify_reports`, `runs`), created by numbered SQL migrations in `atlas/migrations/`.

Changes:

- `hotspots`: + `kind`, `lang_gap` (normalised), `basin_id`, `main_basin_id`, `outlet_sea`, `half`, `endo`; the score columns become the percentile versions.
- `questions`: + `score_components JSON`, `novelty`, `system_id`.
- `sources`: + `family_rule` (which domain rule matched), `wayback_url`, `robots_ok`.
- `claims`: + `source_span` (the exact text from the source), `match_score`, `quote_en` (labelled machine translation).
- `links`: `to_id` can be an entry, an open question or `external:<wikipedia_url>`; + `source_claim_id` for external twins.
- `entries`: + `content_hash`, `verified_hash`, `approved_hash`, `point_id`.
- New `points` (mirrors `config/points.yaml`): `point_id`, `pin`, `river`, `aoi`, `viewpoints JSON`, flags.
- New `data_facts` (from `mart_entry_facts`): `id`, `point_id`, `text`, `dataset`, `as_of`.
- New `advice`: `country`, `fetched_at`, `alert_status`, `summary`, `url`.
- New `entry_events`: status transitions with hash and reason (the audit trail for overrides).

## 9. The reader site

- **Stack:**
  - Astro static site.
  - Content collections with a zod schema that mirrors the frontmatter, so the build fails on a malformed entry.
  - MapLibre GL with OpenFreeMap tiles, loaded on tap; OSM attribution on every map.
  - Hosted on GitHub Pages at `piotr-malek.github.io/atlas-of-why/` (Astro `base` set accordingly). A domain can be added later.
- **Pages:**
  - `/`: map of entries coloured by season, intro, latest entries, seasons.
  - `/stories/[slug]`
  - `/seasons/[id]`
  - `/forces/[id]`
  - `/halves/[id]`: shows "coming in Season 2" until it has entries.
  - `/basins/[id]`: generated only for basins with at least one entry.
  - `/about`: mission, how it's made, sources, licenses, corrections.
  - `/rss.xml`, `/sitemap.xml`
  - `/dbt/`: dbt docs [C44].
- **Data panels** read `marts/*.json` at build time. Every panel shows its source, attribution and as-of date. A stale or failed mart shows the last good data with its date.
- **Performance and access:** see [C37]. Charts have text equivalents (the "This week" sentence is the alt text). No cookies or tracking.
- **Corrections:** `mailto:` the project email (primary) and a GitHub issue template (secondary). Every change is visible in the entry's correction log.

## 10. Your modules and how we work

### Your four areas

1. **API extractors:**
   - ERA5 climate
   - GloFAS river
   - source watch
   - Wikidata / pageviews / article lengths
2. **dbt models:** staging, intermediate and marts for those sources, plus `mart_entry_facts`, the lang_gap normalisation, tests, unit tests and freshness.
3. **LLM steps:** extract (with quote matching), consolidate (with the status rule), verify.
4. Web app: the triage page (FastAPI, Jinja, HTMX).

### Task format

Claude opens a GitHub issue labelled `yours` for each task, containing:

- **Goal:** what the reader or pipeline gets.
- **Contract:** the Pydantic models or table schema, already in the repo.
- **Failing tests:** pytest (or dbt unit tests) against recorded fixtures (real API responses saved once), already in the repo.
- **Plug-in point:** the CLI command or workflow that calls your code.
- **Acceptance:** tests green, ruff clean, one live run on a real point.
- **Hint ladder:** you ask "hint", and each hint is more specific than the last; "take it" means Claude writes it.

Claude builds everything around your modules against the same fixtures, so your pace never blocks Claude's steps. Reviews follow a short rubric: correctness, idempotency, naming, types, tests, and your SQL style rules. Review notes go on the PR or the issue, not into code comments.

### Practice map

| Your task | What you practise |
| --- | --- |
| ERA5 extractor | HTTP client use, Pydantic contracts, Parquet partitions, idempotent writes |
| GloFAS extractor | backfill vs incremental, upserts, the latest-fetch-wins pattern |
| dbt climate + pulse | staging and dedup, day-of-year percentile climatology, normals and anomalies, dbt unit tests, freshness |
| source-watch extractor | change detection, text normalisation, polite crawling, idempotent issue updates |
| discovery extractor | fan-out by country, SPARQL, batching (50 titles per call), merging partial outputs |
| dbt discovery | percentile ranks, the median-normalised lang_gap, slowly changing data |
| extract / consolidate / verify | structured LLM output, verification in code, clustering, evals |
| triage page | FastAPI routing and dependencies, Pydantic request and response models, Jinja templates, HTMX partial updates, TestClient tests |

### Working agreements

- Small commits, one step at a time; Claude commits and pushes its own work without asking.
- `docs/handoff.md` is updated after every step [C45]. The repo gets its own `CLAUDE.md` with these conventions.
- **Local Ollama runs are free.** A standing approval for local runs under about 1 hour is proposed; Claude gives a runtime estimate before longer batches. Any cloud-model call needs your OK with a cost estimate first.
- Claude asks before: creating the public repo, anything that publishes an entry, any new dependency that needs an account.

## 11. Build order, step by step

One session ≈ 2–3 hours. After Phase 0, the work runs in three tracks, in this order [decision: code, then content, then your review]. The step numbers below are for reference; the tracks set the order.

| Order | Track | Steps | How it works |
| --- | --- | --- | --- |
| 1 | Claude builds its code | 1, 2, 4, 6, 11, 13, 14, 16, 18, 20, 21, 24, 25, 27, and Claude's half of 8, 12, 15, 17, 19, 22, 23, 26 | Built against recorded fixtures wherever your module isn't written yet |
| 2 | Claude produces all content | 3, 5, 7, 9 (the 3 gold stories, drafted with claims and verify reports); 10 (region briefs, style guide v2, place kinds, prompts, halves labels) | Claude researches and writes it all; nothing is published until you approve |
| 3 | You review and code, in whatever order suits you | Review and approve the gold stories and the judgment pack; your tasks 1–9; triage; step 28 | Each module is plugged in as it lands, and its live run replaces the fixture |

Trade-offs: the first real entry goes live after you approve gold #1 in track 3, not in week 2. Tuning the prompts against `gold_claim_recall` needs your extract and consolidate tasks (6, 7), so it happens once those land.

### Phase 0: test every assumption (≈ 1–2 sessions)

Nothing gets built until each assumption below passes or has a fallback we've agreed on. Claude writes small throwaway scripts in a scratch folder (they become `spikes/` in the repo later). They run on your laptop, since most of these hosts can't be reached from Claude's sandbox. Results go to `docs/assumptions.md`.

| # | Assumption | Test | Pass when | If it fails |
| --- | --- | --- | --- | --- |
| A1 | JRC v4 tiles are easy to get [C18] | Find the tile index; download the tiles that cover Salt Lake and Kuttanad; open them with rasterio | ~12–14 MB GeoTIFFs, no account, values are months of water (0–12) | Earth Engine export (needs an account) or drop the water line for v1 |
| A2 | Earth Search serves Sentinel-2 as COGs | STAC search `sentinel-2-l2a` over a 5×5 km AOI; windowed read of B03, B08, B11, SCL | Collection name and asset keys confirmed; one window read stays at a few MB | Microsoft Planetary Computer STAC |
| A3 | Open-Meteo Flood snaps to the right river | Query river points for Kuttanad and 2 others; compare the returned coordinates and mean discharge with HydroRIVERS [C40] | Snap within 5 km, mean within 3× of the reach | Move the point by hand; drop the river panel for that entry |
| A4 | Open-Meteo ERA5 history fits the free tier | Fetch 1991–2020 daily for one point; count the calls | Works without a key; total backfill well under 10,000 calls a day | Spread the backfill over several days |
| A5 | HydroBASINS has MAIN_BAS and ENDO [C19] | Download Asia L12; check the fields; compare MAIN_BAS with a NEXT_DOWN walk on 20 basins; read the licence | Fields present, 20/20 agree, licence allows a public site | Use the NEXT_DOWN walk |
| A6 | OpenAlex works with a free key [C15] | Create the account; query a work with the key | 200 with the key; free-tier limits written down | Skip OpenAlex; rely on references [C31] |
| A7 | Wikimedia accepts our User-Agent [C16] | Call MediaWiki, pageviews and the Wikidata Query Service with it | No 403s | Adjust the UA format |
| A8 | Wikidata SPARQL copes with big countries | Run the hotspot query for India; then split by admin area; then QLever | One of the three finishes for India | Narrow the kinds filter [C29] |
| A9 | gemma4:26b fits 32 GB [C17] | Pull it and the MTP variant; run a 16K-context draft prompt; record tokens/s and peak memory | No swapping at `num_ctx` 16384; speed keeps a dossier under 45 min | A smaller quant or `qwen3.6:35b` (the benchmark moves here from step 4) |
| A10 | Embedding models run locally | Pull bge-m3 and qwen3-embedding:0.6b; embed 100 chunks | Both return 1024 dims at usable speed (recall comparison stays in step 4) | Keep whichever runs |
| A11 | A workflow can re-enable workflows [C6] | In a private test repo, disable a workflow, then re-enable it from another workflow through the API | Re-enabled with the workflow's own token (the 60-day part can't be tested) | Rely on the 45-day commit and GitHub's warning email |
| A12 | Rebase-retry handles parallel pushes [C8] | Two test workflows push to one branch at the same moment | Both pushes land within 5 retries | Serialise with one concurrency group |
| A13 | GOV.UK advice has the fields we need | Fetch the Content API page for India | `alert_status` field names confirmed | Store the advice summary text only |
| A14 | dbt-duckdb reads Parquet and runs unit tests | Install current dbt-core + dbt-duckdb; one model over Parquet with one unit test | Builds and the test runs | Pin an older version |
| A15 | Wayback Save Page Now works without an account | Save one source URL; note the rate limit | Snapshot URL comes back | Save at publish time only, in batches |

Done when every row passes or has its fallback adopted. Claude asks before creating the private test repo (A11).

### Phase A: foundations and gold stories (≈ 10 sessions)

**Step 1. Repo skeleton (Claude, 1 session)**

- Confirm, then create the public repo and clone it to `~/Documents/Code/projects/atlas_of_why`.
- Set up `uv` (Python 3.13) with dependency groups, ruff, pytest, LICENSE (MIT code, CC BY-SA content), a README stub, `CLAUDE.md` and `docs/handoff.md`.
- Copy this plan to `docs/plan.md`. The brief was never saved to a file, so it isn't copied.
- Write `config/`: settings.toml, forces.yaml, scope.yaml, seasons/s01.yaml, seas.yaml, source_families.yaml.
- Add `ci.yml`.
- Create the workbench private repo and clone it into `data/workbench/`.
- Done when CI is green on the first push.

**Step 2. Site shell (Claude, 1 session)**

- Astro, a content schema mirroring the frontmatter, the entry layout with a placeholder entry, the map home with lazy MapLibre, About stub, RSS, sitemap.
- `build-site.yml` deploys to Pages.
- Done when the Pages URL shows the map and the placeholder; Lighthouse mobile performance ≥ 90.

**Step 3. Gold #1 Salt Lake: research (Claude, 1–2 sessions)**

- Claude researches from scratch and chooses the angle and the order to tell it in; you review the result.
- Claude finds and reads real sources on the web: English and Bengali Wikipedia, the Ramsar record, papers, press.
- Claude writes `evals/gold/salt-lake/claims.json` in the pipeline's claim schema, with exact source spans. It is also the truth set for `gold_claim_recall`.
- Add the point to `points.yaml`.
- Done when every claim has a URL and an exact span, and the conflicts are listed.

**Step 4. Laptop core (Claude, 1–2 sessions)**

- `atlas/db.py` + migrations; `atlas init` (idempotent).
- `atlas/http.py`: User-Agent, retries, per-host rate limit, disk cache.
- `atlas/llm.py`: OpenAI-compatible, JSON-schema output, runs logging, prompt versions.
- `atlas/embed.py`.
- `atlas status`.
- Pull the models; benchmark gemma4 vs the MTP variant (tokens/s, memory) and the two embedding models; record the results in `docs/models.md`.
- Done when the smoke test returns schema-valid JSON and logs a `runs` row, and `atlas init` runs twice without error.

**Step 5. Gold #1: write, publish (Claude; you review, 1 session)**

- Claude drafts from the claims with its own angle; you review and edit in the workbench.
- Claude does a manual sentence-by-sentence verify, saved as the first verify report.
- A minimal `atlas publish` turns markers into footnotes, writes `claims/salt-lake.json`, saves sources to Wayback, commits and pushes.
- **First public entry.**

**Step 6. Data branch + your task 1 (both, 1–2 sessions)**

- Claude: the `data` branch, `atlas-data publish` (with rebase-retry [C8]), `report-failure`, the dbt project skeleton with a CI target on fixtures, a `weekly-refresh.yml` shell, `entry-assets.yml` (climate part only).
- You: the ERA5 extractor (normals + last 90 days) → `raw/era5/...`.
- Done when a `workflow_dispatch` run writes raw Parquet for Salt Lake to the data branch.

**Step 7. Gold #2 Kuttanad (Claude; you review, 2 sessions)**

- Research tests the Malayalam source path (Malayalam Wikipedia, Kerala government and KAU publications, papers), then write and publish.

**Step 8. Your task 2 + climate panel (both, 1–2 sessions)**

- You: `stg_era5_daily` → `int_climate_normals` → `mart_entry_climate` and the first `mart_entry_facts` rows, with unit tests.
- Claude: the "The year here" climate SVG, "When to see it" (climate part), the as-of display, `atlas sync`.
- Done when Salt Lake and Kuttanad show rain bars on the live site.

**Step 9. Gold #3 Sri Lanka tanks (Claude; you review, 2 sessions)**

- Research tests the Sinhala path and the bimodal monsoon (the computed season start [C42]); write and publish.

**Step 10. Claude-era judgment pack (Claude, 2 sessions)**

- The 7 region briefs → `config/briefs/*.json` (leads only).
- Style guide v2 from what the gold stories taught.
- `place_kinds.yaml` [C29].
- Draft prompts tuned on paper against the gold stories.
- Halves hand labels for 50 hotspots (Claude proposes, you confirm).
- Done when every file is in the repo, so losing Claude now costs speed, not capability.

### Phase B: data platform (≈ 8 sessions)

**Step 11. Seen from space (Claude, 2 sessions)**

- STAC search, windowed reads, SCL clouds, MNDWI, WebP, the `space-latest` release, the backfill since 2019 [C41], `mart_entry_space` (Claude writes these dbt models, since this module isn't yours), the panel.
- Done when all 3 gold entries show a dated image and a water-by-month line.

**Step 12. Your task 3: river pulse (both, 2 sessions)**

- You: the GloFAS extractor (backfill + weekly upsert), `int_discharge_climatology`, `mart_entry_pulse` with the "This week" template.
- Claude: the river curve SVG, the HydroRIVERS ratio test hookup [C40], the `pulse_physics` eval.
- Done when Kuttanad shows the river year and passes both checks.

**Step 13. Static hydrography + halves (Claude, 2 sessions)**

- `static-geo.yml` → release `hydro-v1`; point-in-polygon, `MAIN_BAS`, `ENDO`, the nearest sea, `seas.yaml`.
- Basin and half on entries; season membership rules resolved.
- Done when `halves_check` agrees on ≥ 95% and every miss has been inspected.

**Step 14. Water seasonality (Claude, 1 session)**

- JRC tiles for the points, statistics within 500 m and 2 km, the overlay WebP, the mart, the line on the panel.

**Step 15. Your task 4: source watch (both, 1–2 sessions)**

- You: the extractor (quote presence via MediaWiki or fetch + trafilatura) and `mart_source_status`.
- Claude: `source-watch.yml`, the `re-verify` issue update, "last verified" on the site.
- Done when a planted missing quote opens an issue and marks the entry re-verify.

**Step 16. Heartbeat and the unattended clock (Claude, 1 session)**

- `mart_freshness`, `heartbeat.yml` [C6], `STATUS.md`, dbt docs on Pages, README architecture diagram.
- **Start the 4-week unattended clock.**

### Phase C: discovery and triage (≈ 6 sessions)

**Step 17. Your task 5: discovery (both, 2–3 sessions)**

- You: the Wikidata SPARQL extractor (per country; split by admin area on timeout), pageviews, article lengths (batches of 50); dbt percentile ranks, lang_gap normalisation, `mart_hotspots`.
- Claude: the matrix workflow, the merge job, the kind join.
- First run: the Season 1 countries only, then all core countries.

**Step 18. Season shortlist + questions (Claude, 2 sessions)**

- `atlas season s01` (season_fit, enrichment, research_depth), `atlas questions s01` (prompt q-1, dedupe, scoring with novelty).
- Done when 150+ cards exist.

**Step 19. Your task 9: triage page (both, 2–3 sessions; then you triage)**

- You: FastAPI + Jinja + HTMX on localhost: card view (k/s/l/n/u keys), table view with filters and bulk actions, queue counts, re-ranking by novelty after each keep.
- Claude: the contract (Pydantic models for cards and triage decisions, the novelty re-rank function), failing pytest tests that use FastAPI's TestClient, a wireframe of both views, and a hint ladder from routing to HTMX swaps. Claude reviews the PR.
- `question_quality` eval: target ≥ 25% kept.

**Step 20. Travel advice (Claude, 0.5 session)**

- `atlas advice COUNTRY`, its effects on cards and entries, a staleness warning after 90 days.

### Phase D: dig (≈ 7 sessions)

**Step 21. Expand, gather, chunk (Claude, 2–3 sessions)**

- Wikidata-graph source discovery [C30], references [C31], trafilatura, robots.txt, source families, OpenAlex with key, chunking, relevance filter.

**Step 22. Your task 6: extract (both, 2 sessions)**

- Prompt x-1, quote matching [C32], rejection log, gloss.
- `extraction_precision`: Claude checks 30 random claims against their spans, and you spot-check.

**Step 23. Your task 7: consolidate (both, 1–2 sessions)**

- Clustering, the LLM judge, the status rule in code, conflict notes.

**Step 24. Dossier, twins, evals (Claude, 2 sessions)**

- Dossier md + json, follow-ups, point registration, twins.
- `gold_claim_recall` on the 3 gold questions (target ≥ 60%).
- Tune the prompts until the evals pass. Results go to `evals/results/`.

### Phase E: write and ship (≈ 6 sessions + ongoing)

**Step 25. Draft + lint (Claude, 2 sessions)**

- Prompt w-1 with data facts and the gold example, `[[NEED]]` handling, lint [C33].

**Step 26. Your task 8: verify (both, 1–2 sessions)**

- Prompt v-1, the per-sentence report (readable markdown in the workbench).
- `verify_sensitivity`: Claude plants 10 errors in a gold entry; target ≥ 9 caught.

**Step 27. Approve + full publish (Claude, 1 session)**

- Status machine with hashes [C34], override reasons, high-sensitivity gate, footnotes, the corrections log, Wayback saves.

**Step 28. Ship 7 pipeline entries (you, ongoing)**

- Triage → dig → draft → edit → verify → approve → publish.
- v1 review when 10 entries are live and the 4-week unattended clock has passed. At two months, check: do you still want to keep going?

## 12. One-time setup vs what runs on its own

### One-time setup (you)

- Create the project email address.
- Create an OpenAlex account; put its key in `OPENALEX_API_KEY` in `~/.zshrc` (laptop only).
- Confirm public repo creation (step 1); create the private workbench repo (`gh` can do it).
- Pin the "Weekly heartbeat" issue and keep notifications on for the repo.
- Install the ntfy app and subscribe to the project topic; create a free healthchecks.io account with the project email.
- Pull the Ollama models (`ollama pull gemma4:26b` and the embedding model) in step 4.

### Runs on its own

- Weekly: river and climate refresh (Wed), satellite view (Sat), source watch and heartbeat (Mon), each rebuilding the site.
- On every push of `points.yaml`: entry assets.
- Quarterly: discovery. It refreshes the list of candidate places ("hotspots") from Wikidata, adds pageviews and article lengths per language, and scores them in mart_hotspots, which feeds season shortlists and question cards.
- Failures open or update issues, and GitHub emails you.

### Runs when you start it

- `atlas run` (overnight, plugged in), the triage page, editing, approve, publish, `atlas advice`.

## 13. Evals and definition of done

| Eval | How | Target |
| --- | --- | --- |
| gold_claim_recall | dig the 3 gold questions without the gold text; share of the gold claims found in the dossier | ≥ 60% |
| extraction_precision | 30 random claims checked against their spans | ≥ 90% supported |
| verify_sensitivity | 10 planted errors in a gold entry | ≥ 9 flagged |
| question_quality | share of cards kept in triage | ≥ 25% |
| runtime | wall-clock per dossier from `runs` | under 45 min |
| data_freshness | every mart within target, daily over a month | ≥ 95% of days |
| halves_check | 50 hand-labelled points near the divide | ≥ 95% agree |
| pulse_physics | peak discharge month vs peak rain month upstream | 0–3 months later for monsoon rivers; inspect the rest |
| river_snap (new) | GloFAS mean vs HydroRIVERS mean discharge | within 3× |

**v1 is done when:**

- 10 Season 1 entries are live, with the map, season, half, basin, force, RSS and About pages.
- Water entries show their panels with as-of dates.
- 4 consecutive unattended weeks pass with freshness targets met and dbt tests green.
- `atlas run` resumes cleanly.
- All core countries have hotspots with basin and half.
- There are 150+ cards and triage works.
- Every published sentence is verified or overridden with a reason.
- The evals pass, with results in the repo.
- Two months in, you still want to keep going.

## 14. Risks and things to check at build time

New or changed risks (the brief's own list still applies):

- **Your modules take longer than planned:**
  - Claude's work proceeds against fixtures.
  - A milestone can ship with your task pending.
  - "take it" is always available.
- **Claude access ends before Phase D:** step 10 front-loads the judgment files. Prompt tuning after that is done by you against the evals, which is slower but possible.
- **Memory pressure on 32 GB:**
  - gemma4:26b at ~18 GB plus the KV cache is close to the ~21 GB GPU budget.
  - Close heavy apps for batches.
  - Keep `num_ctx` at 12–16K.
  - Fall back to the MTP or a smaller quant if needed.
- **Most claims are single-source:** mitigated by following references [C31]. If the share of solid groups stays under ~40% on the gold questions, widen gather before tuning prompts.
- **Wikidata SPARQL timeouts for IN/CN/JP:** split by first-level admin area. Fallback: the QLever Wikidata endpoint.
- **Heartbeat revival is unproven** [C6]. In step 16 we can't wait 60 days, so we confirm the API enable call works on a disabled test workflow and rely on the 45-day commit.
- **The workbench is a second repo to keep in sync:** `atlas backup` runs automatically at the end of every `atlas run` and publish.

### Checked before building (Phase 0)

- Open-Meteo Flood API river snapping (store the returned coordinates; confirm the 5 km behaviour in their docs).
- Current dbt-core / dbt-duckdb versions and unit-test syntax.
- HydroSHEDS license wording.
- GOV.UK Content API `alert_status` field names.
- Earth Search collection name (`sentinel-2-l2a`) and band asset keys.
- The JRC v4 tile index.
- OpenAlex free-tier limits with a key.

## 15. Decisions adopted (veto any)

| Decision | Adopted | Why |
| --- | --- | --- |
| Name | Atlas of Why | your choice |
| Content license | CC BY-SA 4.0 (text), MIT (code) | Wikipedia-compatible, reusable by guides and teachers, allows commercial use later |
| Image policy | PD, CC0, CC BY, CC BY-SA only | keeps ads or a book possible |
| Domain | none for v1 (github.io) | zero cost; add later |
| Alerts | GitHub issues + ntfy push + healthchecks.io | your choice |
| Corrections | email first, GitHub issue second | no reader accounts [C13] |
| Byline | "Pedro", as in the brief | confirm before the first publish (step 5) |
| Analytics | none in v1 | no cookies; a privacy-friendly counter would need an account |
| Central Asia / Mongolia | out of discovery until a northern season | scope |
| Private workbench repo | yes [C20] | drafts stay private; draft→edit diffs for tuning |
| Local LLM standing approval | under ~1 h without asking | proposed in section 10; say no if you want per-run asks |
