import hashlib
import json
import shlex
import sys
from datetime import datetime
from pathlib import Path
from typing import Literal

import duckdb
from pydantic import BaseModel

from atlas import config, db, dig, llm, quotes
from atlas.dossier import workbench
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


class Research(BaseModel):
    claims: list[Found]


def fetch_command() -> str:
    script = Path(__file__).resolve().parent / "fetchpage.py"
    return f"{shlex.quote(sys.executable)} -B {shlex.quote(str(script))}"


def _lang(url: str) -> str | None:
    host = url.split("/")[2] if "//" in url else ""
    return host.split(".")[0] if host.endswith(".wikipedia.org") else None


def check(found: list[Found], http: Http) -> tuple[list[dict], list[dict]]:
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
        kept.append({**f.model_dump(), "span": span, "score": match.score})
    return kept, rejected


def load(con: duckdb.DuckDBPyConnection, question_id: str, kept: list[dict], rejected: list[dict]) -> int:
    """Replace the question's sources and claims with the checked research; each claim is its own group r001…"""
    for table in ("claims", "claim_groups", "sources", "claim_rejections"):
        con.execute(f"DELETE FROM {table} WHERE question_id = ?", [question_id])
    con.execute("DELETE FROM chunks WHERE source_id LIKE ?", [f"{question_id}:%"])
    now = datetime.now()
    seen: set[str] = set()
    for position, c in enumerate(kept, start=1):
        position = c.get("position", position)
        source_id = f"{question_id}:src-{hashlib.sha256(c['url'].encode()).hexdigest()[:10]}"
        if source_id not in seen:
            seen.add(source_id)
            con.execute(
                "INSERT INTO sources (id, question_id, url, title, lang, family, family_rule, fetched_at) "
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
        group_id = f"{question_id}:r{position:03d}"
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


def research(
    con: duckdb.DuckDBPyConnection, question: dig.Question, *, refresh: bool = False, client=None, http=None
) -> dict:
    countries = {c.iso2: c.name for c in config.scope().countries}
    fetcher = fetch_command()
    found, run = llm.chat_json(
        con,
        llm.prompt("research"),
        {
            "question": question.text,
            "place": question.place,
            "country": countries.get(question.country, question.country),
            "hook": question.hook or "(none)",
            "fetch": fetcher,
        },
        Research,
        step="research",
        entity=question.id,
        refresh=refresh,
        client=client,
        tools=["WebSearch", "WebFetch", "Bash"],
        allowed=["WebSearch", "WebFetch", f"Bash({fetcher}:*)"],
    )
    kept, rejected = check(found.claims, http or Http(cache_dir=db.data_dir() / "cache" / "http"))
    load(con, question.id, kept, rejected)
    folder = workbench() / "research"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{question.id}.json").write_text(
        json.dumps({"run": run.run_id, "kept": kept, "rejected": rejected}, ensure_ascii=False, indent=1)
    )
    return {
        "claims": len(kept),
        "rejected": len(rejected),
        "sources": len({c["url"] for c in kept}),
        "run": run.run_id,
        "cached": run.cached,
    }
