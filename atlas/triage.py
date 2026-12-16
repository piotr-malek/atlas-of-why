import json
from pathlib import Path
from typing import Annotated, Literal

import duckdb
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from atlas import advice, config, db, questions

Decision = Literal["keep", "skip", "later"]
TEMPLATES = Jinja2Templates(directory=Path(__file__).parent / "templates" / "triage")


class Card(BaseModel):
    id: str
    qid: str
    place: str
    country: str
    system_id: str | None
    text: str
    hook: str | None
    forces: list[str]
    embedded_assumptions: list[str]
    positivity: int | None
    est_depth: int | None
    novelty: float | None
    score: float | None
    lead: str | None = None
    image: dict | None = None
    wikipedia: str | None = None
    advice: str = "not fetched"
    decision: Decision | None = None
    note: str | None = None


class TriageDecision(BaseModel):
    question_id: str
    decision: Decision
    note: str | None = None


class Counts(BaseModel):
    untriaged: int = 0
    keep: int = 0
    skip: int = 0
    later: int = 0


CARD_SQL = """
    SELECT q.id, q.qid, coalesce(h.label, h.enwiki_title, q.qid), h.country, q.system_id, q.text, q.hook, q.forces,
           q.embedded_assumptions, q.positivity, q.est_depth, q.novelty, q.score, hs.enrichment, h.enwiki_title,
           t.decision, t.note
    FROM questions AS q
    JOIN hotspots AS h ON h.qid = q.qid
    LEFT JOIN hotspot_season AS hs ON hs.qid = q.qid AND hs.season_id = q.season_id
    LEFT JOIN triage AS t ON t.question_id = q.id
"""


def _card(con: duckdb.DuckDBPyConnection, row: tuple) -> Card:
    enrichment = json.loads(row[13]) if row[13] else {}
    stored = advice.latest(con, row[3]) if row[3] else None
    return Card(
        id=row[0],
        qid=row[1],
        place=row[2],
        country=row[3],
        system_id=row[4],
        text=row[5],
        hook=row[6],
        forces=row[7] or [],
        embedded_assumptions=json.loads(row[8]) if row[8] else [],
        positivity=row[9],
        est_depth=row[10],
        novelty=row[11],
        score=row[12],
        lead=(enrichment.get("en_lead") or "")[:600] or None,
        image=enrichment.get("image"),
        wikipedia=f"https://en.wikipedia.org/wiki/{row[14].replace(' ', '_')}" if row[14] else None,
        advice=stored.level if stored else "not fetched",
        decision=row[15],
        note=row[16],
    )


def counts(con: duckdb.DuckDBPyConnection, season_id: str) -> Counts:
    rows = con.execute(
        """
        SELECT coalesce(t.decision, 'untriaged'), count(*)
        FROM questions AS q LEFT JOIN triage AS t ON t.question_id = q.id
        WHERE q.season_id = ?
        GROUP BY 1
        """,
        [season_id],
    ).fetchall()
    return Counts(**dict(rows))


def next_card(con: duckdb.DuckDBPyConnection, season_id: str) -> Card | None:
    max_same = config.settings()["scoring"]["question"]["max_same_system_in_a_row"]
    recent = [
        r[0]
        for r in con.execute(
            """
            SELECT q.system_id FROM triage AS t JOIN questions AS q ON q.id = t.question_id
            WHERE q.season_id = ? ORDER BY t.decided_at DESC LIMIT ?
            """,
            [season_id, max_same],
        ).fetchall()
    ]
    tired = recent[0] if len(recent) == max_same and len(set(recent)) == 1 else None
    rows = con.execute(
        CARD_SQL + " WHERE q.season_id = ? AND t.question_id IS NULL ORDER BY q.score DESC NULLS LAST, q.id",
        [season_id],
    ).fetchall()
    pick = next((r for r in rows if r[4] != tired), rows[0] if rows else None)
    return _card(con, pick) if pick else None


def decide(con: duckdb.DuckDBPyConnection, choice: TriageDecision) -> None:
    season_id, components = con.execute(
        "SELECT season_id, score_components FROM questions WHERE id = ?", [choice.question_id]
    ).fetchone()
    con.execute(
        "INSERT OR REPLACE INTO triage (question_id, decision, note, score_components, decided_at) "
        "VALUES (?, ?, ?, ?, now())",
        [choice.question_id, choice.decision, choice.note or None, components],
    )
    if choice.decision == "keep":
        questions.rerank(con, season_id)


def undo(con: duckdb.DuckDBPyConnection, season_id: str) -> str | None:
    row = con.execute(
        """
        SELECT t.question_id, t.decision FROM triage AS t JOIN questions AS q ON q.id = t.question_id
        WHERE q.season_id = ? ORDER BY t.decided_at DESC LIMIT 1
        """,
        [season_id],
    ).fetchone()
    if row is None:
        return None
    con.execute("DELETE FROM triage WHERE question_id = ?", [row[0]])
    if row[1] == "keep":
        questions.rerank(con, season_id)
    return row[0]


def table(
    con: duckdb.DuckDBPyConnection,
    season_id: str,
    *,
    country: str | None = None,
    system: str | None = None,
    decision: str | None = None,
    min_score: float | None = None,
) -> list[Card]:
    where, params = ["q.season_id = ?"], [season_id]
    if country:
        where.append("h.country = ?")
        params.append(country)
    if system:
        where.append("q.system_id = ?")
        params.append(system)
    if decision == "untriaged":
        where.append("t.question_id IS NULL")
    elif decision:
        where.append("t.decision = ?")
        params.append(decision)
    if min_score is not None:
        where.append("q.score >= ?")
        params.append(min_score)
    rows = con.execute(
        CARD_SQL + " WHERE " + " AND ".join(where) + " ORDER BY q.score DESC NULLS LAST, q.id", params
    ).fetchall()
    return [_card(con, r) for r in rows]


def bulk(con: duckdb.DuckDBPyConnection, ids: list[str], decision: Decision) -> None:
    for question_id in ids:
        con.execute(
            "INSERT OR REPLACE INTO triage (question_id, decision, score_components, decided_at) "
            "SELECT id, ?, score_components, now() FROM questions WHERE id = ?",
            [decision, question_id],
        )
    seasons = {r[0] for r in con.execute("SELECT DISTINCT season_id FROM questions").fetchall()}
    if decision == "keep":
        for season_id in seasons:
            questions.rerank(con, season_id)


def create_app(season_id: str = "s01") -> FastAPI:
    app = FastAPI(title="Atlas of Why triage")

    def main(request: Request, con: duckdb.DuckDBPyConnection, message: str | None = None) -> HTMLResponse:
        context = {
            "season": season_id,
            "counts": counts(con, season_id),
            "card": next_card(con, season_id),
            "message": message,
        }
        name = "_main.html" if request.headers.get("HX-Request") else "card.html"
        return TEMPLATES.TemplateResponse(request, name, context)

    @app.get("/", response_class=HTMLResponse)
    def card_view(request: Request):
        with db.connect() as con:
            return main(request, con)

    @app.post("/decide", response_class=HTMLResponse)
    def decide_view(
        request: Request,
        question_id: Annotated[str, Form()],
        decision: Annotated[Decision, Form()],
        note: Annotated[str, Form()] = "",
    ):
        with db.connect() as con:
            decide(con, TriageDecision(question_id=question_id, decision=decision, note=note.strip() or None))
            return main(request, con, f"{decision}: {question_id}")

    @app.post("/undo", response_class=HTMLResponse)
    def undo_view(request: Request):
        with db.connect() as con:
            undone = undo(con, season_id)
            return main(request, con, f"undid {undone}" if undone else "nothing to undo")

    @app.get("/table", response_class=HTMLResponse)
    def table_view(
        request: Request,
        country: str | None = None,
        system: str | None = None,
        decision: str | None = None,
        min_score: str | None = None,
    ):
        score = float(min_score) if min_score else None
        with db.connect() as con:
            cards = table(
                con,
                season_id,
                country=country or None,
                system=system or None,
                decision=decision or None,
                min_score=score,
            )
            context = {
                "season": season_id,
                "counts": counts(con, season_id),
                "cards": cards,
                "filters": {
                    "country": country or "",
                    "system": system or "",
                    "decision": decision or "",
                    "min_score": min_score or "",
                },
                "systems": [s.id for s in config.season(season_id).systems],
                "countries": [
                    r[0]
                    for r in con.execute(
                        "SELECT DISTINCT h.country FROM questions AS q JOIN hotspots AS h USING (qid) "
                        "WHERE q.season_id = ? ORDER BY 1",
                        [season_id],
                    ).fetchall()
                ],
            }
            return TEMPLATES.TemplateResponse(request, "table.html", context)

    @app.post("/bulk")
    def bulk_view(
        decision: Annotated[Decision, Form()],
        ids: Annotated[list[str] | None, Form()] = None,
        back: Annotated[str, Form()] = "/table",
    ):
        with db.connect() as con:
            bulk(con, ids or [], decision)
        return RedirectResponse(back if back.startswith("/table") else "/table", status_code=303)

    return app
