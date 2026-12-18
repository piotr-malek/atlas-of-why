# Atlas of Why

Sourced geography stories for places in Asia: a data platform on GitHub Actions, a local-LLM pipeline on the laptop, an Astro site on Pages.

## Start here

1. Read `docs/handoff.md`: current state, next step, open questions. It is the only file you need to resume.
2. The plan is `docs/plan.md`, mirrored from a Claude Doc where Piotr comments: https://claude.ai/artifact/11Cqh3EmNgzPRTfVoC5Epw. Before a new step, check the doc for new comments; when the doc changes, re-export it to `docs/plan.md`.
3. Phase 0 results (what was verified about each external API) are in `docs/assumptions.md`.

## Working rules

- **Update `docs/handoff.md` often**: whenever a chunk of work lands (not only at the end of a step), edit its sections in place (no session log), commit and push. A cut session must lose at most a few minutes of progress. Keep it under ~20 KB.
- **Piotr's modules are his.** Never write the code for a task labelled `yours` (extractors, dbt models for those sources, extract / consolidate / verify, the triage page) unless he says "take it". Supply the contract, failing tests against recorded fixtures, the plug-in point and a hint ladder; review his PR with notes on the PR, not in code.
- **Build order** (Piotr's decision): Claude's code first, then all content (gold stories, judgment pack), then Piotr reviews content and writes his modules. Build against fixtures where his module is missing.
- **Code comments** only state a fact from outside the file (an upstream quirk, why a threshold is that number). Explanations go in commits, issues and PRs.
- Commit and push without asking, small commits, one step at a time. Ask before: anything that publishes an entry, any dependency that needs an account, any cloud-model call (give a cost estimate). Local Ollama runs under ~1 h need no approval.
- Python 3.13 with `uv`. `uv run ruff check . && uv run ruff format --check . && uv run pytest -q` before every push. Syntax-check with `ast.parse`, never `py_compile`.
- Config over code: thresholds and weights live in `config/settings.toml`.
- **Keep the laptop awake only while work runs.** Wrap a long run so the hold ends with it: `nohup caffeinate -i <command> > data/logs/<name>.log 2>&1 &`; for a process already running, `caffeinate -i -w <pid>`. Never a fixed long timer (`caffeinate -t 43200`): a run that ends at 2 am must let the Mac sleep at 2 am. To hold the Mac awake for a session's own work between runs, use `caffeinate -i -t 3600` and re-arm it each hour only while something still runs. caffeinate does not stop lid-close sleep: a run pauses while the lid is shut (2026-12-17: 33 min) and resumes on wake.

## Layout

- `atlas/`: Python package. `atlas` CLI (laptop) in `cli.py`, `atlas-data` CLI (Actions) in `data_cli.py`, config loader in `config.py`, local DB + migrations in `db.py` / `migrations/`, polite HTTP client in `http.py`, idempotent run log in `runs.py`, Claude Code and Ollama chat (JSON schema) in `llm.py`, embeddings in `embed.py`, versioned prompts in `prompts/`.
- `config/`: settings, forces, scope (countries + local wikis), seasons, seas (sea → half), source families.
- `spikes/`: Phase 0 check scripts (`uv run spikes/<file>.py`); `spikes/cache/` is git-ignored.
- `data/` (git-ignored): `data/workbench/` is the private repo `piotr-malek/atlas-of-why-workbench` (plans, research, drafts, verify reports, experiments); `data/atlas.duckdb`, caches.

## Mac quirk

uv marks `.venv` hidden on macOS and reinstalls the editable package on every `uv run`, so `_editable_impl_atlas_of_why.pth` is hidden and Python 3.13 skips it (`No module named 'atlas'` from the `atlas` script). On the laptop, run the CLI as `uv run python -m atlas <command>` from the repo root. Tests don't depend on it (`pythonpath = ["."]`); in CI (Linux) the `atlas` script works.
