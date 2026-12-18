from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import duckdb

from atlas import db, evals, lint
from atlas.draft import content_hash
from atlas.workbench import workbench


def question_id(slug: str) -> str:
    return f"hand-{slug}"


def entry_path(slug: str) -> Path:
    return workbench() / "gold" / slug / "entry.md"


def _lang(url: str) -> str | None:
    host = urlparse(url).hostname or ""
    return host.split(".")[0] if host.endswith(".wikipedia.org") else None


def import_entry(con: duckdb.DuckDBPyConnection, slug: str) -> dict:
    """Load a gold claim set as claim groups named by its ids and register its entry, so lint/verify/publish read it."""
    truth = evals.gold(slug)
    path = entry_path(slug)
    text = path.read_text()
    front, _ = lint.split_entry(text)
    qid = question_id(slug)
    owner = con.execute("SELECT question_id, status FROM entries WHERE slug = ?", [slug]).fetchone()
    if owner and owner[0] != qid and owner[1] in ("approved", "published"):
        raise ValueError(f"entry {slug} is {owner[1]} for {owner[0]}; not replacing it")

    for table in ("claims", "claim_groups", "sources"):
        con.execute(f"DELETE FROM {table} WHERE question_id = ?", [qid])
    con.execute("DELETE FROM chunks WHERE source_id LIKE ?", [f"{qid}:%"])

    researched = datetime.fromisoformat(truth["researched"])
    sources = {s["id"]: s for s in truth["sources"]}
    for s in truth["sources"]:
        con.execute(
            "INSERT INTO sources (id, question_id, url, title, lang, family, oldid, fetched_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [f"{qid}:{s['id']}", qid, s["url"], s["title"], _lang(s["url"]), s["family"], s.get("revid"), researched],
        )
    notes: dict[str, list[str]] = {}
    for conflict in truth["conflicts"]:
        for ref in conflict["claims"]:
            notes.setdefault(ref, []).append(conflict["note"])
    for position, c in enumerate(truth["claims"], start=1):
        source_id = f"{qid}:{c['source']}"
        group_id = f"{qid}:{c['id']}"
        con.execute(
            "INSERT INTO chunks (id, source_id, position, text) VALUES (?, ?, ?, ?)",
            [group_id, source_id, position, c["span"]],
        )
        con.execute(
            "INSERT INTO claims (id, question_id, chunk_id, text, quote, source_span, match_score, quote_en, "
            "relevance, group_id) VALUES (?, ?, ?, ?, ?, ?, 100, ?, 5, ?)",
            [group_id, qid, group_id, c["claim"], c["quote"], c["span"], c["quote_en"], group_id],
        )
        con.execute(
            "INSERT INTO claim_groups (id, question_id, summary, status, families, conflict_note, position, topic) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                group_id,
                qid,
                c["claim"],
                "conflicting" if c["id"] in notes else "single_source",
                [sources[c["source"]]["family"]],
                " ".join(notes.get(c["id"], [])) or None,
                position,
                c["section"],
            ],
        )

    digest = content_hash(text)
    rel = str(path.relative_to(db.data_dir()))
    if not owner or owner[0] != qid:
        con.execute(
            "INSERT OR REPLACE INTO entries (slug, question_id, point_id, status, path, content_hash) "
            "VALUES (?, ?, ?, 'draft', ?, ?)",
            [slug, qid, front.get("point_id"), rel, digest],
        )
        con.execute(
            "INSERT INTO entry_events (slug, from_status, to_status, content_hash, reason) "
            "VALUES (?, ?, 'draft', ?, ?)",
            [slug, owner[1] if owner else None, digest, f"gold import (was {owner[0]})" if owner else "gold import"],
        )
    return {"question_id": qid, "claims": len(truth["claims"]), "sources": len(truth["sources"]), "replaced": owner}
