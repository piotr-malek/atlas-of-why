import json
from dataclasses import dataclass

import duckdb

from atlas import config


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
