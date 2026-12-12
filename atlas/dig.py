import json
from dataclasses import dataclass

import duckdb
from pydantic import BaseModel, Field

from atlas import config, llm


@dataclass(frozen=True)
class Question:
    id: str
    qid: str
    system_id: str | None
    text: str
    hook: str
    forces: list[str]
    assumptions: list[str]
    place: str
    country: str
    enwiki_title: str | None


class Expansion(BaseModel):
    sub_questions: list[str] = Field(min_length=4, max_length=10)
    openalex_queries: list[str] = Field(min_length=2, max_length=4)
    wikipedia_titles: list[str] = Field(default_factory=list, max_length=5)


def load(con: duckdb.DuckDBPyConnection, question_id: str) -> Question:
    row = con.execute(
        """
        SELECT q.id, q.qid, q.system_id, q.text, q.hook, q.forces, q.embedded_assumptions,
               coalesce(h.label, h.enwiki_title, q.qid), h.country, h.enwiki_title
        FROM questions AS q
        JOIN hotspots AS h USING (qid)
        WHERE q.id = ?
        """,
        [question_id],
    ).fetchone()
    if row is None:
        raise KeyError(f"question {question_id} (with its hotspot) not found")
    assumptions = json.loads(row[6]) if row[6] else []
    return Question(
        id=row[0],
        qid=row[1],
        system_id=row[2],
        text=row[3],
        hook=row[4] or "",
        forces=list(row[5] or []),
        assumptions=[a if isinstance(a, str) else a.get("text", "") for a in assumptions],
        place=row[7],
        country=row[8],
        enwiki_title=row[9],
    )


def briefs_for(question: Question) -> list[config.Brief]:
    return [b for b in config.briefs() if b.applies_to(question.country, question.system_id)]


def expand(con: duckdb.DuckDBPyConnection, question: Question, *, refresh: bool = False, client=None) -> Expansion:
    countries = {c.iso2: c.name for c in config.scope().countries}
    forces = {f.id: f.name for f in config.forces()}
    leads = [lead for brief in briefs_for(question) for lead in brief.leads]
    variables = {
        "place": question.place,
        "country": countries.get(question.country, question.country),
        "question": question.text,
        "hook": question.hook or "(none given)",
        "forces": ", ".join(forces.get(f, f) for f in question.forces) or "(none given)",
        "leads": "\n".join(f"- {lead}" for lead in leads) or "- (no brief for this region yet)",
    }
    expansion, _ = llm.chat_json(
        con,
        llm.prompt("expand"),
        variables,
        Expansion,
        step="expand",
        entity=question.id,
        refresh=refresh,
        client=client,
    )
    rows = (
        [("sub", text) for text in expansion.sub_questions]
        + [("assumption", text) for text in question.assumptions if text]
        + [("openalex_query", text) for text in expansion.openalex_queries]
    )
    con.execute("DELETE FROM subquestions WHERE question_id = ?", [question.id])
    con.executemany(
        "INSERT INTO subquestions VALUES (?, ?, ?, ?, ?)",
        [(f"{question.id}:{kind[0]}{i}", question.id, kind, i, text) for i, (kind, text) in enumerate(rows)],
    )
    return expansion


def subquestions(con: duckdb.DuckDBPyConnection, question_id: str, kinds: tuple[str, ...]) -> list[str]:
    placeholders = ", ".join("?" for _ in kinds)
    return [
        row[0]
        for row in con.execute(
            f"SELECT text FROM subquestions WHERE question_id = ? AND kind IN ({placeholders}) ORDER BY position",
            [question_id, *kinds],
        ).fetchall()
    ]


def suggested_titles(con: duckdb.DuckDBPyConnection, question_id: str) -> list[str]:
    row = con.execute(
        "SELECT output FROM runs WHERE step = 'expand' AND entity = ? AND status = 'ok' ORDER BY id DESC LIMIT 1",
        [question_id],
    ).fetchone()
    return json.loads(row[0]).get("wikipedia_titles", []) if row and row[0] else []
