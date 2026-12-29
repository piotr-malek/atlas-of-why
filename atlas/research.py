import hashlib
import shlex
import sys
from datetime import datetime
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import duckdb
from pydantic import BaseModel

from atlas import config, quotes
from atlas.http import Http
from atlas.webtext import fetch

FAMILY = {"scholarly": "scholarly", "official": "official", "press": "press", "wikipedia": "wikipedia"}


class Found(BaseModel):
    claim: str
    url: str
    title: str
    quote: str
    source_kind: Literal["scholarly", "official", "press", "wikipedia", "general", "other"]
    topic: Literal["land_and_water", "people", "change", "reader_question", "mechanism"]


def fetch_command() -> str:
    script = Path(__file__).resolve().parent / "fetchpage.py"
    return f"{shlex.quote(sys.executable)} -B {shlex.quote(str(script))}"


def _lang(url: str) -> str | None:
    host = url.split("/")[2] if "//" in url else ""
    return host.split(".")[0] if host.endswith(".wikipedia.org") else None


def check(found: list[Found], http: Http, around: int = 0) -> tuple[list[dict], list[dict]]:
    """Keep a claim only if its quote is on the page it names; widen the span to the sentences around it."""
    thresholds = config.settings()["thresholds"]
    pages: dict[str, object] = {}
    kept, rejected = [], []
    for f in found:
        if f.url not in pages:
            pages[f.url] = fetch(http, f.url)
        page = pages[f.url]
        if page is None:
            rejected.append({**f.model_dump(), "reason": "page not fetchable", "score": 0})
            continue
        match = quotes.find(f.quote, page.text, thresholds["quote_fuzzy_min"])
        if not match.ok:
            rejected.append({**f.model_dump(), "reason": match.reason, "score": match.score})
            continue
        span = quotes.widen(page.text, match.span, f.claim, thresholds["span_widen_sentences"])
        span = quotes.around(page.text, span, around) if around else span
        kept.append({**f.model_dump(), "span": span, "score": match.score})
    return kept, rejected


def claim_hosts(con: duckdb.DuckDBPyConnection, question_id: str) -> dict[str, str]:
    """Claim id (r001…) → the site its source page is on."""
    rows = con.execute(
        """
        SELECT g.id, s.url
        FROM claim_groups AS g
        JOIN claims AS cl ON cl.group_id = g.id
        JOIN chunks AS ch ON ch.id = cl.chunk_id
        JOIN sources AS s ON s.id = ch.source_id
        WHERE g.question_id = ?
        """,
        [question_id],
    ).fetchall()
    return {
        gid.removeprefix(f"{question_id}:"): (urlparse(url).hostname or "").removeprefix("www.") for gid, url in rows
    }


def load(
    con: duckdb.DuckDBPyConnection, question_id: str, kept: list[dict], rejected: list[dict], prefix: str = "r"
) -> int:
    """Replace the question's claims with the checked research; each claim is its own group r001….

    Another prefix (v for the visitor block) replaces only its own groups and keeps the story's."""
    if prefix == "r":
        for table in ("claims", "claim_groups", "sources", "claim_rejections"):
            con.execute(f"DELETE FROM {table} WHERE question_id = ?", [question_id])
        con.execute("DELETE FROM chunks WHERE source_id LIKE ?", [f"{question_id}:%"])
    else:
        for table in ("claims", "claim_groups", "chunks"):
            con.execute(f"DELETE FROM {table} WHERE id LIKE ?", [f"{question_id}:{prefix}%"])
    now = datetime.now()
    seen: set[str] = set()
    for position, c in enumerate(kept, start=1):
        position = c.get("position", position)
        source_id = f"{question_id}:src-{hashlib.sha256(c['url'].encode()).hexdigest()[:10]}"
        if source_id not in seen:
            seen.add(source_id)
            con.execute(
                "INSERT OR IGNORE INTO sources (id, question_id, url, title, lang, family, family_rule, fetched_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    source_id,
                    question_id,
                    c["url"],
                    c["title"],
                    _lang(c["url"]),
                    FAMILY.get(c["source_kind"], "other"),
                    f"research:{c['source_kind']}",
                    now,
                ],
            )
        group_id = f"{question_id}:{prefix}{position:03d}"
        con.execute(
            "INSERT INTO chunks (id, source_id, position, text) VALUES (?, ?, ?, ?)",
            [group_id, source_id, position, c["span"]],
        )
        con.execute(
            "INSERT INTO claims (id, question_id, chunk_id, text, quote, source_span, match_score, relevance, "
            "group_id) VALUES (?, ?, ?, ?, ?, ?, ?, 5, ?)",
            [group_id, question_id, group_id, c["claim"], c["quote"], c["span"], c["score"], group_id],
        )
        con.execute(
            "INSERT INTO claim_groups (id, question_id, summary, status, families, position, topic, answers) "
            "VALUES (?, ?, ?, 'single_source', ?, ?, ?, ?)",
            [
                group_id,
                question_id,
                c["claim"],
                [FAMILY.get(c["source_kind"], "other")],
                position,
                c.get("topic", "reader_question"),
                c.get("answers") or None,
            ],
        )
    for r in rejected:
        con.execute(
            "INSERT INTO claim_rejections (question_id, chunk_id, claim, quote, reason, score) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [question_id, r["url"], r["claim"], r["quote"], r["reason"], r["score"]],
        )
    return len(kept)
