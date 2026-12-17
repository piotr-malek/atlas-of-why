# Eval results (2026-12-16/17, the 3 gold questions)

The JSON files hold the latest run (the "Now" row). Rows above it are earlier runs.

Run with `uv run python -m atlas eval <recall|precision|sensitivity|runtime> --slug <slug>`; each writes a JSON file here. Model: gemma4:26b and bge-m3 on Ollama.

| Eval | Kuttanad | Salt Lake | Sri Lanka tanks | Target | Pass |
| --- | --- | --- | --- | --- | --- |
| gold_claim_recall, in the dossier | 19% of 48 | 15% of 61 | 22% of 68 | ≥ 60% | no |
| gold_claim_recall, among all extracted claims | 38% (265 claims) | 33% (304) | 25% (152) | | |
| extraction_precision (30 random claims) | 22/30 | 23/30 | 24/30 | ≥ 90% | no |
| verify_sensitivity (10 planted errors) | 10/10, all 10 originals supported | | | ≥ 9 | yes |
| runtime, expand to dossier | 52 min (one extract re-run included) | 32 min (plus a 10 min runaway answer, now capped) | 18 min | < 45 min | 2 of 3 |
| Sri Lanka tanks, extract prompt v2 (2026-12-17) | | | recall 25% in the dossier, 28% of 143 extracted; precision 25/30 (4 partly, 1 unsupported) | | no |
| Sri Lanka tanks, gather v2 (ranked Wikipedia links + press; old fill order, 16 of 25 sources Wikipedia) | | | recall 31% in the dossier (101 claims), **54% of 249 extracted**; precision 22/30 | | no |
| **Now (2026-12-17): gather v2 + round-robin fill, all claim groups to the dossier, wider spans** | **52%** in the dossier (cited 15%), 52% of 190 extracted; precision **30/30** | **38%** (cited 10%), 38% of 208; precision 26/30 (23/30 before wider spans) | **54%** (cited 16%), 54% of 257; precision 26/30 | ≥ 60%; ≥ 27/30 | no (precision: Kuttanad yes) |
| halves_check | 57/58 (`halves_check.md`) | | | ≥ 95% | yes |

A gold claim counts as found when a pipeline claim scores bge-m3 cosine ≥ 0.75 against it.

## What the misses say

- **Recall:** the dig gathered 25 sources but not the ones that carry most gold facts (Scroll on the 2018 floods, Deccan Chronicle and the Thanneermukkom bund article on the barrier, Mongabay on families leaving). Facts about the bund, fish and recent floods are missing from the extracted claims, not only from the dossier. First lever: gather more press and Wikipedia pages linked from the main article (the bund, the spillway) before tuning prompts. Embedding matching also undercounts: a match between "Kuttanad is a river delta in Kerala" and "Kuttanad is a delta region on the west coast" scores below the threshold.
- **Precision:** 6 of the 8 "partly" claims add a place name, actor or date that is in the chunk but not in the quoted span ("Farmers in 1972 filled the gap…" where the span lacks the year). Tighten the extract prompt so a claim says only what its quote says, or widen the stored span to the sentence before.
- **Extract prompt v2** (numbers, dates and actors must sit inside the quote), re-run on Sri Lanka tanks: precision 24 → 25 of 30, but still 4 partly-supported claims, so the prompt alone does not fix them; recall 22% → 25%. The JSON files above hold the v2 run for Sri Lanka tanks.
- **Gather v2** on Sri Lanka tanks: extracted recall 28% → 54% (Tank cascade system, Kala Wewa and Mongabay now gathered); the dossier keeps only 101 of 249 claims and loses about half of the gold facts found, so dossier selection is now the main gap. Precision 22/30 is a new sample of 30 from a new claim set (±3 between runs).
- **Dossier cut:** `groups_for` passed the first 90 groups by relevance (2 or 3, ties by family count). Of the gold facts found, Sri Lanka keeps 21 of 37 at 90 groups, 32 at 150, 37 with all 231; Kuttanad 14, 22 and 25 of 48. Ordering groups by cosine to the question and sub-questions does no better: the gold facts are spread over the list. The cap is now `dossier_max_groups` (300) with the 16k context; 90 groups made a 3.8k-token prompt, all 231 about 8.5k. Recall now also reports `recall_cited`: gold facts in groups the dossier cites.
- **Now:** with every group passed, recall in the dossier equals recall among extracted claims, so the remaining gap is in gather and extract. Salt Lake is lowest: its gather took three other Indian Ramsar wetlands (Sambhar, Harike, Tso Kar) because "pages naming the country first" promotes them, and missed Bidhannagar (Salt Lake City, ranked 17th of 156) and Bidyadhari River (not linked). The dossier cites 15-30 groups in its 6-12 points, so `recall_cited` stays at 10-16%; the draft still sees all groups. Dossier prompts: 6.6k (168 groups) to 8.9k tokens (239 groups), about 110 s each.
- **Sensitivity:** the first run marked 2 correct sentences of the gold entry as partly supported, which was right ("from the hills" and "the bottom of a lake" went beyond the cited claims); the gold entry was fixed. The planted errors live in the private workbench (`evals/plants/`), since they quote the unpublished entry.
