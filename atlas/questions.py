import hashlib
import json

import duckdb
import numpy as np
from pydantic import BaseModel, Field

from atlas import config, embed, llm


class Card(BaseModel):
    text: str = Field(max_length=200)
    hook: str = Field(max_length=300)
    forces: list[str] = Field(min_length=1, max_length=3)
    embedded_assumptions: list[str] = Field(default_factory=list)
    positivity: int = Field(ge=1, le=5)
    est_depth: int = Field(ge=1, le=5)


class Cards(BaseModel):
    cards: list[Card] = Field(min_length=1, max_length=6)


def _unit(vectors) -> np.ndarray:
    matrix = np.asarray(vectors, dtype=np.float32)
    return matrix / np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-12)


def question_id(qid: str, text: str) -> str:
    return f"{qid}-" + hashlib.sha256(text.encode()).hexdigest()[:8]


def novelty(candidate: np.ndarray, kept: np.ndarray) -> float:
    if kept.size == 0:
        return 1.0
    return float(1 - max(0.0, (kept @ candidate).max()))


def kept_vectors(con: duckdb.DuckDBPyConnection, season_id: str) -> np.ndarray:
    rows = con.execute(
        """
        SELECT q.embedding FROM questions AS q
        LEFT JOIN triage AS t ON t.question_id = q.id
        WHERE q.season_id = ? AND q.embedding IS NOT NULL AND (t.decision = 'keep' OR q.id LIKE 'gold-%')
        """,
        [season_id],
    ).fetchall()
    return _unit([r[0] for r in rows]) if rows else np.zeros((0, 1), dtype=np.float32)


def score(season_score: float, card: Card, novel: float) -> tuple[float, dict]:
    w = config.settings()["scoring"]["question"]
    parts = {
        "season_score": round(season_score, 4),
        "positivity": card.positivity,
        "est_depth": card.est_depth,
        "novelty": round(novel, 4),
    }
    total = (
        w["season_score"] * season_score
        + w["positivity"] * card.positivity / 5
        + w["est_depth"] * card.est_depth / 5
        + w["novelty"] * novel
    )
    return round(total, 4), parts


def prune(con: duckdb.DuckDBPyConnection, season_id: str, client=None) -> int:
    current = llm.prompt("questions").id
    model = (client or llm.default_client()).model_for("questions")
    stale = """
        FROM questions AS q
        JOIN runs AS r ON r.id = q.run_id
        LEFT JOIN hotspot_season AS hs ON hs.qid = q.qid AND hs.season_id = q.season_id
        LEFT JOIN triage AS t ON t.question_id = q.id
        WHERE q.season_id = ? AND t.question_id IS NULL
          AND (r.prompt_version IS DISTINCT FROM ? OR r.model IS DISTINCT FROM ? OR NOT coalesce(hs.shortlisted, false))
    """
    ids = [row[0] for row in con.execute(f"SELECT q.id {stale}", [season_id, current, model]).fetchall()]
    if ids:
        con.execute("DELETE FROM questions WHERE id IN (SELECT unnest(?))", [ids])
    return len(ids)


def generate(
    con: duckdb.DuckDBPyConnection,
    season_id: str,
    *,
    limit: int | None = None,
    qid: str | None = None,
    client=None,
    progress=None,
) -> tuple[int, int]:
    prune(con, season_id, client=client)
    season = config.season(season_id)
    systems = {s.id: s.name for s in season.systems}
    countries = {c.iso2: c.name for c in config.scope().countries}
    forces = config.forces()
    force_ids = {f.id for f in forces}
    threshold = config.settings()["thresholds"]["question_dedupe_cosine"]
    spots = con.execute(
        """
        SELECT h.qid, coalesce(h.label, h.enwiki_title), h.country, coalesce(h.kind, 'place'), hs.system_id,
               hs.season_score, hs.enrichment
        FROM hotspot_season AS hs JOIN hotspots AS h USING (qid)
        WHERE hs.season_id = ? AND hs.shortlisted AND (? IS NULL OR h.qid = ?)
        ORDER BY hs.season_score DESC
        """,
        [season_id, qid, qid],
    ).fetchall()[:limit]
    existing = con.execute("SELECT embedding FROM questions WHERE embedding IS NOT NULL").fetchall()
    seen = _unit([r[0] for r in existing]) if existing else np.zeros((0, 1024), dtype=np.float32)
    kept = kept_vectors(con, season_id)
    made = dropped = 0
    for n, (qid, place, country, kind, system_id, season_score, enrichment) in enumerate(spots, 1):
        info = json.loads(enrichment) if enrichment else {}
        context = (
            "\n\n".join(
                f"{label}: {text[:1800]}"
                for label, text in [
                    ("English Wikipedia", info.get("en_lead")),
                    (f"{info.get('local_wiki', 'local')} Wikipedia", info.get("local_lead")),
                    ("Wikivoyage", info.get("wikivoyage")),
                ]
                if text
            )
            or "(no context)"
        )
        cards, run = llm.chat_json(
            con,
            llm.prompt("questions"),
            {
                "place": place,
                "country": countries.get(country, country),
                "kind": kind.replace("_", " "),
                "season": season.name,
                "theme": " ".join(season.theme.split()),
                "system": systems.get(system_id, "none"),
                "context": context,
                "forces": "\n".join(f"- {f.id}: {f.name}" for f in forces),
            },
            Cards,
            step="questions",
            entity=qid,
            client=client,
        )
        texts = [c.text for c in cards.cards]
        vectors = _unit(embed.embed(con, texts, step="questions_embed", entity=qid, client=client))
        for card, vector in zip(cards.cards, vectors, strict=True):
            if seen.size and seen.shape[1] == vector.shape[0] and (seen @ vector).max() >= threshold:
                dropped += 1
                continue
            novel = novelty(vector, kept) if kept.shape[1] == vector.shape[0] else 1.0
            total, parts = score(season_score, card, novel)
            con.execute(
                """
                INSERT OR REPLACE INTO questions (id, qid, season_id, system_id, text, hook, forces,
                    embedded_assumptions, positivity, est_depth, novelty, score, score_components, embedding, run_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    question_id(qid, card.text),
                    qid,
                    season_id,
                    system_id,
                    card.text,
                    card.hook,
                    [f for f in card.forces if f in force_ids] or None,
                    json.dumps(card.embedded_assumptions),
                    card.positivity,
                    card.est_depth,
                    novel,
                    total,
                    json.dumps(parts),
                    vector.tolist(),
                    run.run_id,
                ],
            )
            seen = np.vstack([seen, vector]) if seen.size else vector[None, :]
            made += 1
        if progress:
            progress(n, len(spots), made, dropped)
    return made, dropped


def rerank(con: duckdb.DuckDBPyConnection, season_id: str) -> int:
    """Recompute novelty and score of untriaged cards against the questions kept so far [C28]."""
    kept = kept_vectors(con, season_id)
    rows = con.execute(
        """
        SELECT q.id, q.embedding, q.positivity, q.est_depth, hs.season_score
        FROM questions AS q
        JOIN hotspot_season AS hs ON hs.qid = q.qid AND hs.season_id = q.season_id
        LEFT JOIN triage AS t ON t.question_id = q.id
        WHERE q.season_id = ? AND t.question_id IS NULL AND q.embedding IS NOT NULL
        """,
        [season_id],
    ).fetchall()
    for qid, vector, positivity, depth, season_score in rows:
        v = _unit([vector])[0]
        novel = novelty(v, kept) if kept.size and kept.shape[1] == v.shape[0] else 1.0
        card = Card(text="x", hook="x", forces=["x"], positivity=positivity or 1, est_depth=depth or 1)
        total, parts = score(season_score or 0, card, novel)
        con.execute(
            "UPDATE questions SET novelty = ?, score = ?, score_components = ? WHERE id = ?",
            [novel, total, json.dumps(parts), qid],
        )
    return len(rows)
