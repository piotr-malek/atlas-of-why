import hashlib
import json
import re
from pathlib import Path
from typing import Literal

import duckdb
import yaml
from pydantic import BaseModel

from atlas import db, lint, llm
from atlas.draft import content_hash
from atlas.workbench import workbench

FLAGGED = ("unsupported", "partly")


class Verdict(BaseModel):
    verdict: Literal["supported", "partly", "unsupported", "no_claim"]
    problem: str | None = None
    fix: str | None = None


class KeyedVerdict(Verdict):
    key: str


class Verdicts(BaseModel):
    sentences: list[KeyedVerdict]


NON_LATIN = re.compile(r"[\u0370-\u1cff\u3040-\ud7af]{3}")
NOTE_TARGET = re.compile(r"\]\(note:[a-z0-9-]+\)")


def sentence_key(sentence: str) -> str:
    """The sentence's words and markers; which note a link points to does not change what it claims."""
    return hashlib.sha256(" ".join(NOTE_TARGET.sub("]", sentence).split()).encode()).hexdigest()[:12]


def latest(slug: str) -> list[dict] | None:
    reports = sorted((workbench() / "verify").glob(f"{slug}-*.json"), key=lambda p: p.stat().st_mtime)
    return json.loads(reports[-1].read_text()) if reports else None


def keyed(text: str) -> list[tuple[str, str, str]]:
    """(section, sentence, key) for every sentence verify checks, body first, then the visitor block."""
    front, body = lint.split_entry(text)
    pairs = [(name, s) for name, part in lint.sections(body) for s in lint.sentences(part)]
    return [(where, s, sentence_key(s)) for where, s in pairs + lint.visit_sentences(front)]


def evidence_for(con: duckdb.DuckDBPyConnection, question_id: str, refs: list[str]) -> str:
    lines = []
    for ref in refs:
        if ref.startswith("d."):
            fact_id = ref[2:].replace(".", ":", 1)
            row = con.execute("SELECT text, dataset, as_of FROM data_facts WHERE id = ?", [fact_id]).fetchone()
            lines.append(f"[{ref}] dataset {row[1]} (as of {row[2]}): {row[0]}" if row else f"[{ref}] (not found)")
            continue
        group = con.execute("SELECT id, summary FROM claim_groups WHERE id = ?", [f"{question_id}:{ref}"]).fetchone()
        if not group:
            lines.append(f"[{ref}] (not found)")
            continue
        lines.append(f"[{ref}] {group[1]}")
        for span, title, family in con.execute(
            """
            SELECT cl.source_span, s.title, s.family
            FROM claims AS cl
            JOIN chunks AS ch ON ch.id = cl.chunk_id
            JOIN sources AS s ON s.id = ch.source_id
            WHERE cl.group_id = ?
            ORDER BY cl.relevance DESC
            LIMIT 4
            """,
            [group[0]],
        ).fetchall():
            lines.append(f'    - {title} ({family}): "{" ".join(span.split())}"')
    return "\n".join(lines) or "(no evidence cited)"


def quotes_for(con: duckdb.DuckDBPyConnection, question_id: str, refs: list[str]) -> list[dict]:
    """The stored source text behind each citation, with an English version when the page is in another language."""
    out = []
    for ref in refs:
        if ref.startswith("d."):
            row = con.execute(
                "SELECT text, dataset FROM data_facts WHERE id = ?", [ref[2:].replace(".", ":", 1)]
            ).fetchone()
            out.append({"ref": ref, "title": f"dataset {row[1]}" if row else None, "quote": row[0] if row else None})
            continue
        rows = con.execute(
            """
            SELECT cl.source_span, cl.quote_en, g.summary, s.title, s.url, s.lang
            FROM claim_groups AS g
            JOIN claims AS cl ON cl.group_id = g.id
            JOIN chunks AS ch ON ch.id = cl.chunk_id
            JOIN sources AS s ON s.id = ch.source_id
            WHERE g.id = ?
            ORDER BY cl.relevance DESC
            LIMIT 4
            """,
            [f"{question_id}:{ref}"],
        ).fetchall()
        for span, quote_en, summary, title, url, lang in rows:
            foreign = lang not in (None, "en", "www") or bool(NON_LATIN.search(span))
            out.append(
                {
                    "ref": ref,
                    "title": title,
                    "url": url,
                    "quote": " ".join(span.split()),
                    "translation": quote_en if foreign else None,
                    "summary": summary if foreign and not quote_en else None,
                }
            )
        if not rows:
            out.append({"ref": ref, "title": None, "quote": None})
    return out


def context_path(slug: str) -> Path:
    return workbench() / "verify" / "context" / f"{slug}.json"


def context_verdicts(slug: str) -> dict[str, dict]:
    """What the second checker (atlas/settle.py) said, by sentence key; empty until it has run."""
    path = context_path(slug)
    return json.loads(path.read_text()) if path.exists() else {}


def overrides(slug: str) -> dict[str, str]:
    path = workbench() / "overrides" / f"{slug}.yaml"
    return (yaml.safe_load(path.read_text()) or {}) if path.exists() else {}


def latest_results(con: duckdb.DuckDBPyConnection, slug: str) -> list[dict]:
    row = con.execute(
        "SELECT path FROM verify_reports WHERE slug = ? ORDER BY created_at DESC LIMIT 1", [slug]
    ).fetchone()
    path = (db.data_dir() / row[0]).with_suffix(".json") if row else None
    return json.loads(path.read_text()) if path and path.exists() else []


def verify(
    con: duckdb.DuckDBPyConnection,
    slug: str,
    *,
    refresh: bool = False,
    client=None,
    reuse: list[dict] | None = None,
) -> Path:
    """Check the sentences that changed since the last report (or reuse) and their neighbours; refresh checks all."""
    slug_row = con.execute("SELECT question_id, path FROM entries WHERE slug = ?", [slug]).fetchone()
    if not slug_row:
        raise KeyError(f"no entry {slug}")
    question_id, rel_path = slug_row
    text = (db.data_dir() / rel_path).read_text()
    digest = content_hash(text)
    front, _ = lint.split_entry(text)
    checked = [(section, sentence, key, lint.markers(sentence)) for section, sentence, key in keyed(text)]
    client = client or llm.default_client()
    if reuse is None and not refresh:
        reuse = latest(slug)
    kept = {
        r["key"]: Verdict(verdict=r["first"])
        if r.get("first")
        else Verdict(**{k: r[k] for k in ("verdict", "problem", "fix")})
        for r in reuse or []
    }
    changed = [i for i, c in enumerate(checked) if c[2] not in kept]
    for i in changed:
        for j in (i - 1, i + 1):
            if 0 <= j < len(checked) and checked[j][0] == checked[i][0]:
                kept.pop(checked[j][2], None)
    todo = [c for c in checked if c[2] not in kept]
    verdicts = kept | (_batch(con, slug, front.get("title", slug), question_id, todo, refresh, client) if todo else {})
    missing = Verdict(verdict="unsupported", problem="the checker returned no verdict for this sentence")
    results = [
        {"section": section, "sentence": sentence, "key": key, **verdicts.get(key, missing).model_dump()}
        for section, sentence, key, _ in checked
    ]
    second = context_verdicts(slug)
    for r in results:
        found = second.get(r["key"], {})
        if found.get("verdict") == "fact" and r["verdict"] not in FLAGGED:
            r |= {"first": r["verdict"], "verdict": "partly", "problem": found["problem"]}
    written = overrides(slug)
    open_items = [r for r in results if r["verdict"] in FLAGGED and r["key"] not in written]
    folder = workbench() / "verify"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{slug}-{digest}.md"
    lines = [
        f"# Verify report: {front.get('title', slug)}",
        "",
        f"Entry hash `{digest}`. {len(results)} sentences: "
        + ", ".join(
            f"{v} {sum(r['verdict'] == v for r in results)}" for v in ("supported", "partly", "unsupported", "no_claim")
        )
        + f". Open (no override): {len(open_items)}.",
        "",
        "Write an override in `overrides/<slug>.yaml` as `<key>: <reason>` to accept a sentence as it is.",
        "",
    ]
    for r in results:
        mark = {"supported": "✅", "partly": "🟡", "unsupported": "❌", "no_claim": "·"}[r["verdict"]]
        lines.append(f"- {mark} `{r['key']}` ({r['section']}) {r['sentence']}")
        if r["problem"]:
            lines.append(f"  - problem: {r['problem']}")
        if r["fix"]:
            lines.append(f"  - fix: {r['fix']}")
        if r["key"] in written:
            lines.append(f"  - override: {written[r['key']]}")
    path.write_text("\n".join(lines) + "\n")
    (folder / f"{slug}-{digest}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))
    con.execute(
        "INSERT OR REPLACE INTO verify_reports (id, slug, content_hash, path, sentences, unsupported) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [f"{slug}-{digest}", slug, digest, str(path.relative_to(db.data_dir())), len(results), len(open_items)],
    )
    return path


def _batch(con, slug: str, title: str, question_id: str, checked: list, refresh: bool, client) -> dict[str, Verdict]:
    refs = list(dict.fromkeys(ref for *_, sentence_refs in checked for ref in sentence_refs))
    sentences = "\n".join(f"- {key} [{', '.join(r) or 'no citation'}] {sentence}" for _, sentence, key, r in checked)
    result, _ = llm.chat_json(
        con,
        llm.prompt("verify_batch"),
        {"title": title, "evidence": evidence_for(con, question_id, refs), "sentences": sentences},
        Verdicts,
        step="verify",
        entity=slug,
        refresh=refresh,
        client=client,
    )
    return {v.key: Verdict(**v.model_dump(exclude={"key"})) for v in result.sentences}
