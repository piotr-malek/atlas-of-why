import hashlib

import duckdb
import httpx
from pydantic import BaseModel, Field, ValidationError

from atlas import config, dig, llm, quotes


class ExtractedClaim(BaseModel):
    claim: str = Field(min_length=8, max_length=400)
    quote: str = Field(min_length=8, max_length=800)
    quote_en: str | None = None
    relevance: int = Field(ge=1, le=3)


class Extraction(BaseModel):
    claims: list[ExtractedClaim] = Field(max_length=8)


def claim_id(chunk_id: str, quote: str) -> str:
    return "c" + hashlib.sha256(f"{chunk_id}|{quote}".encode()).hexdigest()[:10]


def extract(
    con: duckdb.DuckDBPyConnection, question: dig.Question, *, refresh: bool = False, client=None, progress=None
) -> tuple[int, int]:
    thresholds = config.settings()["thresholds"]
    countries = {c.iso2: c.name for c in config.scope().countries}
    subs = dig.subquestions(con, question.id, ("sub", "assumption"))
    chunks = con.execute(
        """
        SELECT c.id, c.heading, c.text, s.title, s.family, s.lang
        FROM chunks AS c
        JOIN sources AS s ON s.id = c.source_id
        WHERE s.question_id = ?
        ORDER BY c.relevance DESC
        """,
        [question.id],
    ).fetchall()
    con.execute("DELETE FROM claims WHERE question_id = ?", [question.id])
    con.execute("DELETE FROM claim_rejections WHERE question_id = ?", [question.id])
    kept = rejected = 0
    for n, (chunk_id, heading, text, title, family, lang) in enumerate(chunks, 1):
        variables = {
            "place": question.place,
            "country": countries.get(question.country, question.country),
            "question": question.text,
            "subquestions": "\n".join(f"- {s}" for s in subs),
            "title": title or "untitled",
            "family": family,
            "lang": lang or "unknown language",
            "heading": heading or "(none)",
            "text": text,
        }
        try:
            result, run = llm.chat_json(
                con,
                llm.prompt("extract"),
                variables,
                Extraction,
                step="extract",
                entity=chunk_id,
                refresh=refresh,
                client=client,
            )
        except (httpx.HTTPError, ValidationError) as e:
            rejected += 1
            con.execute(
                "INSERT INTO claim_rejections (question_id, chunk_id, claim, reason) VALUES (?, ?, '', ?)",
                [question.id, chunk_id, f"model error: {type(e).__name__}"],
            )
            if progress:
                progress(n, len(chunks), kept, rejected)
            continue
        seen: set[str] = set()
        for item in result.claims:
            match = quotes.find(item.quote, text, thresholds["quote_fuzzy_min"])
            reason = None
            if not match.ok:
                reason = match.reason
            elif item.relevance < thresholds["claim_relevance_min"]:
                reason = f"relevance {item.relevance}"
            elif match.span in seen:
                reason = "duplicate quote in this chunk"
            if reason:
                rejected += 1
                con.execute(
                    "INSERT INTO claim_rejections (question_id, chunk_id, claim, quote, reason, score, run_id) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [question.id, chunk_id, item.claim, item.quote, reason, match.score, run.run_id],
                )
                continue
            seen.add(match.span)
            kept += 1
            con.execute(
                "INSERT OR REPLACE INTO claims (id, question_id, chunk_id, text, quote, source_span, match_score, "
                "quote_en, relevance, run_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    claim_id(chunk_id, match.span),
                    question.id,
                    chunk_id,
                    item.claim,
                    item.quote,
                    quotes.widen(text, match.span, item.claim, thresholds["span_widen_sentences"]),
                    match.score,
                    item.quote_en,
                    item.relevance,
                    run.run_id,
                ],
            )
        if progress:
            progress(n, len(chunks), kept, rejected)
    return kept, rejected
