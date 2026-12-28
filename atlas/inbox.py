"""to-review/: one page per entry with what Piotr still has to decide, and an index."""

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import duckdb
import yaml

from atlas import db, lint, settle, verify
from atlas.draft import content_hash
from atlas.verify import FLAGGED, quotes_for, sentence_key
from atlas.workbench import workbench

MARK = {"unsupported": "❌", "partly": "🟡", "supported": "🆕", "no_claim": "🆕"}
QUOTED = re.compile(r"[\"“][^\"”]{8,}[\"”]")
LEGEND = "Only sentences with a number in **[brackets]** need a decision; the number is their place in the list above."
ASKS = {
    "contradiction": "the sources contradict each other",
    "evidence": "the sources can't settle it",
    "hook": "the true version changes the title, opening or ending",
    "sensitive": "deaths, safety or blame",
}


def _report(slug: str, digest: str | None) -> list[dict] | None:
    path = workbench() / "verify" / f"{slug}-{digest}.json"
    return json.loads(path.read_text()) if digest and path.exists() else None


def _overrides(slug: str) -> dict:
    path = workbench() / "overrides" / f"{slug}.yaml"
    return (yaml.safe_load(path.read_text()) or {}) if path.exists() else {}


def items(results: list[dict], approved: set[str] | None, written: dict) -> list[dict]:
    """Sentences to decide: flagged without an override, and (for a story approved before) every new sentence."""
    out = []
    for r in results:
        if r["key"] in written:
            continue
        if r["verdict"] in FLAGGED or (approved is not None and r["key"] not in approved):
            out.append(r)
    return out


def rewrite(results: list[dict], approved: set[str] | None) -> bool:
    """A live story whose sections hold more new sentences than old ones: read whole, not sentence by sentence."""
    told = [r for r in results if not r["section"].startswith("Visit") and r["section"] != "Questions readers ask"]
    return approved is not None and sum(r["key"] not in approved for r in told) > len(told) / 2


def accepted(results: list[dict], written: dict) -> list[dict]:
    """Sentences kept as they are on an override, with the reason."""
    return [r | {"reason": written[r["key"]]} for r in results if r["key"] in written]


def _quote_lines(r: dict) -> list[str]:
    """What the cited sources say, word for word, so a reader can judge without opening them."""
    if "quotes" not in r:
        return []
    if not r["quotes"]:
        return ["   - Source text: none, the sentence cites nothing."]
    lines = ["   - Source text:"]
    for q in r["quotes"]:
        if not q["quote"]:
            lines.append(f"     - `{q['ref']}`: not found")
            continue
        name = f"[{q['title']}]({q['url']})" if q.get("url") else q["title"]
        lines.append(f"     - `{q['ref']}` {name}: “{q['quote']}”")
        if q.get("translation"):
            lines.append(f"       - In English: “{q['translation']}”")
        elif q.get("summary"):
            lines.append(f"       - In English (a summary, not a word-for-word translation): {q['summary']}")
    return lines


def _reviewed() -> dict:
    path = workbench() / "reviewed.yaml"
    return (yaml.safe_load(path.read_text()) or {}) if path.exists() else {}


def mark_reviewed(slug: str, digest: str) -> None:
    """Record that Piotr approved this text through the review loop."""
    done = _reviewed() | {slug: digest}
    (workbench() / "reviewed.yaml").write_text(yaml.safe_dump(done, sort_keys=True))


def _pins(slug: str, published: dict) -> list[dict]:
    path = workbench() / "places" / f"{slug}.yaml"
    pins = (yaml.safe_load(path.read_text()) or []) if path.exists() else []
    live = [(p["name"], p["lat"], p["lon"]) for p in published.get(slug, [])]
    return [] if [(p["name"], p["lat"], p["lon"]) for p in pins] == live else pins


def _tagged(text: str, tags: dict[str, str], marks: dict[str, str] | None = None) -> str:
    paras = []
    for para in text.split("\n\n"):
        para = " ".join(para.split())
        if not para:
            continue
        out = []
        for s in lint.SENTENCE.split(para):
            if not s.strip():
                continue
            key = sentence_key(s.strip())
            n, mark = tags.get(key), (marks or {}).get(key)
            clean = lint.MARKER.sub("", s).replace("  ", " ").strip()
            out.append((f"{mark} " if mark else "") + clean + (f" **[{n}]**" if n else ""))
        paras.append("\n".join(out))
    return "\n\n".join(paras)


def _settled(kept: list[dict], changed: list[dict]) -> list[str]:
    """Everything decided without Piotr, folded, each with the source words it rests on."""
    lines = [
        "<details>",
        f"<summary>Settled by Claude: {len(changed)} changed, {len(kept)} kept (nothing to do here)</summary>",
        "",
    ]
    if changed:
        lines += ["### The checker was right: changed", ""]
        for r in changed:
            lines.append(f"- Before: {lint.MARKER.sub('', r['sentence']).strip()}")
            lines.append(f"  - After: {lint.MARKER.sub('', r['text']).strip() if r.get('text') else '(cut)'}")
            lines.append(f"  - Objection: {r['problem']}")
            lines += [f"  - Why: {r['reason']}"] if r.get("reason") else []
        lines.append("")
    if kept:
        lines += ["### The checker was wrong: kept", ""]
        for r in kept:
            lines.append(f"- {lint.MARKER.sub('', r['sentence']).strip()} · `{r['key']}`")
            lines += [f"  - Objection: {r['problem']}"] if r.get("problem") else []
            unquoted = r.get("quotes") and not QUOTED.search(r["reason"]) and not r["reason"].startswith(settle.OWN)
            note = " (quotes no source: judge by the source text below)" if unquoted else ""
            lines.append(f"  - Claude's reason{note}: {r['reason']}")
            lines += _quote_lines(r) if unquoted else []
        lines.append("")
    return [*lines, "</details>", ""]


def page(
    slug: str,
    text: str,
    state: dict,
    todo: list[dict],
    pins: list[dict],
    kept: list[dict] | None = None,
    log: dict[str, dict] | None = None,
) -> str:
    front, body = lint.split_entry(text)
    kept, log = kept or [], log or {}
    tags = {r["key"]: str(i) for i, r in enumerate(todo, 1)}
    marks = {r["key"]: MARK[r["verdict"]] for r in todo}
    changed = [v for v in log.values() if v["action"] in ("rewrite", "delete")]
    lines = [f"# {front.get('title', slug)}", "", f"**{state['line']}**", ""]
    if todo:
        lines += ["## To decide", ""]
        for i, r in enumerate(todo, 1):
            new = (
                " · new since the live version"
                if state["approved"] is not None and r["key"] not in state["approved"]
                else ""
            )
            asked = log.get(r["key"], {})
            why = f" · {ASKS[asked['ask']]}" if asked.get("ask") else ""
            lines.append(f"{i}. {MARK[r['verdict']]} {r['section']}{why}{new} · `{r['key']}`")
            lines.append(f"   > {lint.MARKER.sub('', r['sentence']).strip()}")
            if r["verdict"] in FLAGGED:
                lines.append(f"   - Problem: {r['problem']}")
                if asked.get("reason"):
                    lines.append(f"   - The choice: {asked['reason']}")
                if fix := asked.get("text") or r["fix"]:
                    lines.append(f"   - Claude suggests: {lint.MARKER.sub('', fix).strip()}")
                lines += _quote_lines(r)
            lines.append("")
    if pins:
        lines += ["## Map pins to check", ""]
        for p in pins:
            lines.append(
                f"- {p['name']} ({p['kind']}): "
                f"[{p['lat']:.4f}, {p['lon']:.4f}](https://www.openstreetmap.org/?mlat={p['lat']}&mlon={p['lon']}#map=13/{p['lat']}/{p['lon']})"
            )
        lines.append("")
    lines += ["## Full story", "", *([LEGEND, ""] if todo else []), f"*{front.get('dek', '')}*", ""]
    for name, part in lint.sections(body) or [("", body)]:
        lines += ([f"### {name}", ""] if name else []) + [_tagged(part, tags, marks), ""]
    visit = front.get("visit") or {}
    shown = [(label, visit[key]) for key, label in lint.VISIT_FIELDS.items() if visit.get(key)]
    if shown:
        lines += ["### Visitor block", ""]
        for label, value in shown:
            lines += [f"**{label}.** {_tagged(value, tags, marks)}", ""]
    if kept or changed:
        lines += _settled(kept, changed)
    return "\n".join(lines).rstrip() + "\n"


def build(con: duckdb.DuckDBPyConnection) -> Path:
    """Rewrite to-review/: a page for each entry with something left to decide, and README.md listing them."""
    folder = workbench() / "to-review"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.md"):
        old.unlink()
    places_file = db.data_dir().parent / "site" / "src" / "places.json"
    published = json.loads(places_file.read_text()) if places_file.exists() else {}
    rows = []
    reviewed = _reviewed()
    for slug, rel, approved_hash, question_id in con.execute(
        "SELECT slug, path, approved_hash, question_id FROM entries ORDER BY slug"
    ).fetchall():
        text = (db.data_dir() / rel).read_text()
        digest = content_hash(text)
        if digest == approved_hash and reviewed.get(slug) == digest:
            continue
        results = _report(slug, digest)
        before = _report(slug, approved_hash)
        approved = {r["key"] for r in before} if before is not None else None
        pins = _pins(slug, published)
        kept = []
        if results is None:
            todo, line = [], "Not verified for its current text yet: run `atlas verify` first."
        else:
            written = _overrides(slug)
            rewritten = rewrite(results, approved)
            todo, kept = items(results, None if rewritten else approved, written), accepted(results, written)
            for r in todo + kept:
                r["quotes"] = quotes_for(con, question_id, lint.markers(r["sentence"]))
            checked = bool(verify.context_verdicts(slug))
            flagged = sum(r["verdict"] in FLAGGED for r in todo)
            if approved is None:
                line = f"New, never approved. {flagged} to decide; read the story below for style."
            elif digest == approved_hash:
                line = f"Live on the site, approved before the review loop: read it whole. {flagged} flagged."
            elif rewritten:
                line = f"Rewritten since the live version: read it whole. {flagged} to decide."
            else:
                new = len(todo) - flagged
                line = f"Live version on the site. {flagged} flagged, {new} new or changed sentences to read."
            line += "" if checked else " Not settled yet: run `atlas settle` first."
        state = {"line": line, "approved": approved, "results": results}
        (folder / f"{slug}.md").write_text(page(slug, text, state, todo, pins, kept, settle.settled(slug)))
        whole = approved is None or (results is not None and rewrite(results, approved))
        rows.append((slug, approved is not None, whole, results is not None, todo, pins, kept))
    index = [
        "# To review",
        "",
        "Rebuilt by `atlas inbox` (and after every verify, approve and publish). Every page lists the open sentences,"
        " the full text, and what Claude settled (folded).",
        "",
    ]
    for heading, notes in (("Stories", False), ("Notes", True)):
        picked = [r for r in rows if r[0].startswith("note-") == notes]
        index += [f"## {heading}", ""]
        if not picked:
            index += ["Nothing to review.", ""]
            continue
        index += ["| Entry | Live | Flagged | New to read | Kept by Claude | Pins |", "|---|---|---|---|---|---|"]
        for slug, live, whole, verified, todo, pins, kept in picked:
            flagged = sum(r["verdict"] in FLAGGED for r in todo)
            new = "whole story" if whole else len(todo) - flagged
            cells = (flagged, new) if verified else ("not verified", "")
            index.append(
                f"| [{slug}]({slug}.md) | {'yes' if live else 'no'} | {cells[0]} | {cells[1]} "
                f"| {len(kept) or ''} | {len(pins) or ''} |"
            )
        index.append("")
    (folder / "README.md").write_text("\n".join(index))
    return folder


PR_BODY = """Review page for `{slug}`, rebuilt by `atlas inbox`.

- Read the story for style and comment on any line that needs a change. One sentence per line.
- **To decide**, at the top, lists only what Claude could not settle: sources that contradict each other or can't settle
  a point, a fix that changes the title, opening or ending, and anything about deaths, safety or blame.
- What Claude settled is folded at the bottom, with the source's words. Nothing to do there.
- Then set the label **approved** or **needs changes** (GitHub does not let a PR's author approve it).
- **approved** also accepts Claude's suggestion for every sentence still listed under To decide.
- Tell Claude when you are done: approved entries get published, the rest updated and pushed here again.

This PR is never merged; it is closed once the entry is approved for its current text."""


def _git(*args: str, env: dict | None = None) -> str:
    done = subprocess.run(["git", *args], cwd=workbench(), capture_output=True, text=True, check=True, env=env)
    return done.stdout.strip()


def _gh(*args: str) -> str:
    return subprocess.run(["gh", *args], cwd=workbench(), capture_output=True, text=True, check=True).stdout.strip()


def _commit_page(slug: str, page_path: Path, parent: str) -> str | None:
    """Commit the page onto parent without touching the checkout; None when it is unchanged."""
    with tempfile.TemporaryDirectory() as tmp:
        env = os.environ | {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        _git("read-tree", parent, env=env)
        blob = _git("hash-object", "-w", str(page_path))
        _git("update-index", "--add", "--cacheinfo", f"100644,{blob},to-review/{slug}.md", env=env)
        tree = _git("write-tree", env=env)
    if tree == _git("rev-parse", f"{parent}^{{tree}}"):
        return None
    return _git("commit-tree", tree, "-p", parent, "-m", f"Review page for {slug}")


def sync_prs(only: list[str] | None = None) -> list[str]:
    """One open PR per page in to-review/ (branch review/<slug>); close the PRs of entries with no page left.

    A page gets a new PR only when it is named in only; without it, open PRs are updated and closed, none opened."""
    _git("fetch", "-q", "origin")
    pages = {p.stem: p for p in (workbench() / "to-review").glob("*.md") if p.stem != "README"}
    open_prs = {
        pr["headRefName"].removeprefix("review/"): pr["number"]
        for pr in json.loads(_gh("pr", "list", "--state", "open", "--json", "number,headRefName", "--limit", "200"))
        if pr["headRefName"].startswith("review/")
    }
    log = []
    if unknown := set(only or []) - set(pages):
        raise ValueError(f"no review page for {', '.join(sorted(unknown))}")
    for slug, path in sorted(pages.items()):
        if slug not in (only or open_prs):
            continue
        branch = f"review/{slug}"
        has_branch = bool(_git("ls-remote", "--heads", "origin", branch))
        parent = f"origin/{branch}" if has_branch and slug in open_prs else "origin/main"
        commit = _commit_page(slug, path, _git("rev-parse", parent))
        if commit:
            _git(
                "push",
                "-q",
                *(["--force"] if parent == "origin/main" else []),
                "origin",
                f"{commit}:refs/heads/{branch}",
            )
        if slug not in open_prs:
            url = _gh(
                "pr",
                "create",
                "--head",
                branch,
                "--base",
                "main",
                "--title",
                f"Review: {slug}",
                "--body",
                PR_BODY.format(slug=slug),
            )
            log.append(f"opened {url}")
        elif commit:
            log.append(f"updated #{open_prs[slug]} ({slug})")
    for slug, number in open_prs.items():
        if slug not in pages and (only is None or slug in only):
            _gh("pr", "close", str(number), "--delete-branch", "--comment", "Approved for its current text.")
            log.append(f"closed #{number} ({slug})")
    return log
