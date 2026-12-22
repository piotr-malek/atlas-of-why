"""to-review/: one page per entry with what Piotr still has to decide, and an index."""

import json
from pathlib import Path

import duckdb
import yaml

from atlas import db, lint
from atlas.draft import content_hash
from atlas.verify import sentence_key
from atlas.workbench import workbench

FLAGGED = ("unsupported", "partly")
MARK = {"unsupported": "❌", "partly": "🟡", "supported": "✅", "no_claim": "·"}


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


def _pins(slug: str, published: dict) -> list[dict]:
    path = workbench() / "places" / f"{slug}.yaml"
    pins = (yaml.safe_load(path.read_text()) or []) if path.exists() else []
    live = [(p["name"], p["lat"], p["lon"]) for p in published.get(slug, [])]
    return [] if [(p["name"], p["lat"], p["lon"]) for p in pins] == live else pins


def _tagged(text: str, tags: dict[str, int]) -> str:
    paras = []
    for para in text.split("\n\n"):
        para = " ".join(para.split())
        if not para:
            continue
        out = []
        for s in lint.SENTENCE.split(para):
            if not s.strip():
                continue
            n = tags.get(sentence_key(s.strip()))
            out.append(lint.MARKER.sub("", s).replace("  ", " ").strip() + (f" **[{n}]**" if n else ""))
        paras.append(" ".join(out))
    return "\n\n".join(paras)


def page(slug: str, text: str, state: dict, todo: list[dict], pins: list[dict]) -> str:
    front, body = lint.split_entry(text)
    tags = {r["key"]: i for i, r in enumerate(todo, 1)}
    lines = [f"# {front.get('title', slug)}", "", f"**{state['line']}**", ""]
    if todo:
        lines += ["## To decide", ""]
        for i, r in enumerate(todo, 1):
            new = (
                " · new since the live version"
                if state["approved"] is not None and r["key"] not in state["approved"]
                else ""
            )
            lines.append(f"{i}. {MARK[r['verdict']]} {r['section']}{new} · `{r['key']}`")
            lines.append(f"   > {lint.MARKER.sub('', r['sentence']).strip()}")
            if r["verdict"] in FLAGGED:
                lines.append(f"   - Problem: {r['problem']}")
                if r["fix"]:
                    lines.append(f"   - Suggested fix: {r['fix']}")
            lines.append("")
    if pins:
        lines += ["## Map pins to check", ""]
        for p in pins:
            lines.append(
                f"- {p['name']} ({p['kind']}): "
                f"[{p['lat']:.4f}, {p['lon']:.4f}](https://www.openstreetmap.org/?mlat={p['lat']}&mlon={p['lon']}#map=13/{p['lat']}/{p['lon']})"
            )
        lines.append("")
    lines += ["## Full story", "", f"*{front.get('dek', '')}*", ""]
    for name, part in lint.sections(body) or [("", body)]:
        lines += ([f"### {name}", ""] if name else []) + [_tagged(part, tags), ""]
    visit = front.get("visit") or {}
    shown = [(label, visit[key]) for key, label in lint.VISIT_FIELDS.items() if visit.get(key)]
    if shown:
        lines += ["### Visitor block", ""]
        for label, value in shown:
            lines += [f"**{label}.** {_tagged(value, tags)}", ""]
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
    for slug, rel, approved_hash in con.execute(
        "SELECT slug, path, approved_hash FROM entries ORDER BY slug"
    ).fetchall():
        text = (db.data_dir() / rel).read_text()
        digest = content_hash(text)
        if digest == approved_hash:
            continue
        results = _report(slug, digest)
        before = _report(slug, approved_hash)
        approved = {r["key"] for r in before} if before is not None else None
        pins = _pins(slug, published)
        if results is None:
            todo, line = [], "Not verified for its current text yet: run `atlas verify` first."
        else:
            todo = items(results, approved, _overrides(slug))
            flagged = sum(r["verdict"] in FLAGGED for r in todo)
            if approved is None:
                line = f"New, never approved. {flagged} flagged sentences to decide; read the whole story below."
            else:
                new = len(todo) - flagged
                line = f"Live version on the site. {flagged} flagged, {new} new or changed sentences to read."
        state = {"line": line, "approved": approved}
        (folder / f"{slug}.md").write_text(page(slug, text, state, todo, pins))
        rows.append((slug, approved is not None, results is not None, todo, pins))
    index = [
        "# To review",
        "",
        "Rebuilt by `atlas inbox` (and after every verify, approve and publish). Settled sentences are left out.",
        "",
    ]
    for heading, notes in (("Stories", False), ("Notes", True)):
        picked = [r for r in rows if r[0].startswith("note-") == notes]
        index += [f"## {heading}", ""]
        if not picked:
            index += ["Nothing to review.", ""]
            continue
        index += ["| Entry | Live | Flagged | New to read | Pins |", "|---|---|---|---|---|"]
        for slug, live, verified, todo, pins in picked:
            flagged = sum(r["verdict"] in FLAGGED for r in todo)
            new = len(todo) - flagged if live else "whole story"
            cells = (flagged, new) if verified else ("not verified", "")
            index.append(
                f"| [{slug}]({slug}.md) | {'yes' if live else 'no'} | {cells[0]} | {cells[1]} | {len(pins) or ''} |"
            )
        index.append("")
    (folder / "README.md").write_text("\n".join(index))
    return folder
