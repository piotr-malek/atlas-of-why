import hashlib
import json
from pathlib import Path
from typing import Literal

import duckdb
import yaml
from pydantic import BaseModel

from atlas import db, lint, llm
from atlas.dossier import workbench
from atlas.draft import content_hash


class Verdict(BaseModel):
    verdict: Literal["supported", "partly", "unsupported", "no_claim"]
    problem: str | None = None
    fix: str | None = None


class KeyedVerdict(Verdict):
    key: str


class Verdicts(BaseModel):
    sentences: list[KeyedVerdict]


def sentence_key(sentence: str) -> str:
    return hashlib.sha256(" ".join(sentence.split()).encode()).hexdigest()[:12]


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
    """Check every sentence; with reuse (an earlier report's results), only sentences whose text changed."""
    slug_row = con.execute("SELECT question_id, path FROM entries WHERE slug = ?", [slug]).fetchone()
    if not slug_row:
        raise KeyError(f"no entry {slug}")
    question_id, rel_path = slug_row
    text = (db.data_dir() / rel_path).read_text()
    digest = content_hash(text)
    front, body = lint.split_entry(text)
    checked = [
        (section, sentence, sentence_key(sentence), lint.markers(sentence))
        for section, section_text in lint.sections(body)
        for sentence in lint.sentences(section_text)
    ]
    client = client or llm.default_client()
    kept = {r["key"]: Verdict(**{k: r[k] for k in ("verdict", "problem", "fix")}) for r in reuse or []}
    todo = [c for c in checked if c[2] not in kept]
    if isinstance(client, llm.ClaudeCode):
        verdicts = kept | (
            _batch(con, slug, front.get("title", slug), question_id, todo, refresh, client) if todo else {}
        )
    else:
        verdicts = dict(kept)
        for _, sentence, key, refs in todo:
            verdicts[key], _ = llm.chat_json(
                con,
                llm.prompt("verify"),
                {
                    "title": front.get("title", slug),
                    "sentence": sentence,
                    "evidence": evidence_for(con, question_id, refs),
                },
                Verdict,
                step="verify",
                entity=f"{slug}:{key}",
                refresh=refresh,
                client=client,
            )
    missing = Verdict(verdict="unsupported", problem="the checker returned no verdict for this sentence")
    results = [
        {"section": section, "sentence": sentence, "key": key, **verdicts.get(key, missing).model_dump()}
        for section, sentence, key, _ in checked
    ]
    written = overrides(slug)
    open_items = [r for r in results if r["verdict"] in ("unsupported", "partly") and r["key"] not in written]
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
