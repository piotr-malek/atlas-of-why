# Eval results (2026-12-16, Kuttanad gold question)

Run with `uv run python -m atlas eval <recall|precision|sensitivity|runtime>`; each writes a JSON file here. Model: gemma4:26b and bge-m3 on Ollama.

| Eval | Result | Target | Pass |
| --- | --- | --- | --- |
| gold_claim_recall | 19% of 48 gold claims matched in the dossier; 38% among all 265 extracted claims (cosine ≥ 0.75) | ≥ 60% | no |
| extraction_precision | 22/30 supported, 8 partly, 0 unsupported | ≥ 90% | no |
| verify_sensitivity | 10/10 planted errors flagged; the 10 unchanged sentences all supported | ≥ 9 | yes |
| runtime | 52 min for the dig (expand to dossier), including one extract re-run | < 45 min | no |
| halves_check | 57/58 (see `halves_check.md`) | ≥ 95% | yes |

## What the misses say

- **Recall:** the dig gathered 25 sources but not the ones that carry most gold facts (Scroll on the 2018 floods, Deccan Chronicle and the Thanneermukkom bund article on the barrier, Mongabay on families leaving). Facts about the bund, fish and recent floods are missing from the extracted claims, not only from the dossier. First lever: gather more press and Wikipedia pages linked from the main article (the bund, the spillway) before tuning prompts. Embedding matching also undercounts: a match between "Kuttanad is a river delta in Kerala" and "Kuttanad is a delta region on the west coast" scores below the threshold.
- **Precision:** 6 of the 8 "partly" claims add a place name, actor or date that is in the chunk but not in the quoted span ("Farmers in 1972 filled the gap…" where the span lacks the year). Tighten the extract prompt so a claim says only what its quote says, or widen the stored span to the sentence before.
- **Sensitivity:** the first run marked 2 correct sentences of the gold entry as partly supported, which was right ("from the hills" and "the bottom of a lake" went beyond the cited claims); the gold entry was fixed. The planted errors live in the private workbench (`evals/plants/`), since they quote the unpublished entry.
