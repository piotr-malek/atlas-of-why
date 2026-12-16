import duckdb
import numpy as np
from pydantic import BaseModel, Field

from atlas import config, dig, embed, llm

MAX_CLUSTER = 12


class JudgedGroup(BaseModel):
    members: list[int] = Field(min_length=1)
    summary: str = Field(min_length=8, max_length=400)
    conflicting: bool
    conflict_note: str | None = None


class Judgement(BaseModel):
    groups: list[JudgedGroup] = Field(min_length=1)


def _unit(vectors: list[list[float]]) -> np.ndarray:
    matrix = np.asarray(vectors, dtype=np.float32)
    return matrix / np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-12)


def cluster(vectors: np.ndarray, threshold: float, max_size: int = MAX_CLUSTER) -> list[list[int]]:
    """Leader clustering on unit vectors: a claim joins the first cluster whose centroid it is close enough to."""
    clusters: list[list[int]] = []
    sums: list[np.ndarray] = []
    for i, vector in enumerate(vectors):
        best, best_score = None, threshold
        for c, total in enumerate(sums):
            if len(clusters[c]) >= max_size:
                continue
            centroid = total / max(np.linalg.norm(total), 1e-12)
            score = float(centroid @ vector)
            if score >= best_score:
                best, best_score = c, score
        if best is None:
            clusters.append([i])
            sums.append(vector.copy())
        else:
            clusters[best].append(i)
            sums[best] += vector
    return clusters


def status(families: set[str], conflicting: bool) -> str:
    if conflicting:
        return "conflicting"
    strong = config.source_families().families
    if len(families) >= 2 or any(strong.get(f, {}).get("counts_as_strong") for f in families):
        return "solid"
    return "single_source"


def _valid(judgement: Judgement, size: int) -> bool:
    members = sorted(m for g in judgement.groups for m in g.members)
    return members == list(range(1, size + 1))


def consolidate(con: duckdb.DuckDBPyConnection, question: dig.Question, *, refresh: bool = False, client=None) -> dict:
    threshold = config.settings()["thresholds"]["claim_cluster_cosine"]
    rows = con.execute(
        """
        SELECT cl.id, cl.text, cl.relevance, s.family, s.title, s.id
        FROM claims AS cl
        JOIN chunks AS ch ON ch.id = cl.chunk_id
        JOIN sources AS s ON s.id = ch.source_id
        WHERE cl.question_id = ?
        ORDER BY cl.relevance DESC, cl.id
        """,
        [question.id],
    ).fetchall()
    if not rows:
        return {"claims": 0, "groups": 0}
    vectors = embed.embed(con, [r[1] for r in rows], step="consolidate_embed", entity=question.id, client=client)
    con.executemany(
        "UPDATE claims SET embedding = ? WHERE id = ?", [(v, r[0]) for v, r in zip(vectors, rows, strict=True)]
    )
    groups: list[tuple[list[int], str, bool, str | None]] = []
    for members in cluster(_unit(vectors), threshold):
        if len(members) == 1:
            groups.append((members, rows[members[0]][1], False, None))
            continue
        listing = "\n".join(
            f"{n}. {rows[i][1]} (source: {rows[i][4] or 'untitled'}, {rows[i][3]})" for n, i in enumerate(members, 1)
        )
        judgement, _ = llm.chat_json(
            con,
            llm.prompt("consolidate"),
            {"question": question.text, "claims": listing},
            Judgement,
            step="consolidate",
            entity=f"{question.id}:{rows[members[0]][0]}",
            refresh=refresh,
            client=client,
        )
        if not _valid(judgement, len(members)):
            groups += [([i], rows[i][1], False, None) for i in members]
            continue
        for g in judgement.groups:
            groups.append(([members[m - 1] for m in g.members], g.summary, g.conflicting, g.conflict_note))

    def weight(group) -> tuple:
        members = group[0]
        return (-max(rows[i][2] for i in members), -len({rows[i][5] for i in members}), rows[members[0]][0])

    groups.sort(key=weight)
    con.execute("UPDATE claims SET group_id = NULL WHERE question_id = ?", [question.id])
    con.execute("DELETE FROM claim_groups WHERE question_id = ?", [question.id])
    counts: dict[str, int] = {}
    for n, (members, summary, conflicting, note) in enumerate(groups, 1):
        group_id = f"{question.id}:g{n}"
        families = {rows[i][3] for i in members}
        group_status = status(families, conflicting)
        counts[group_status] = counts.get(group_status, 0) + 1
        con.execute(
            "INSERT INTO claim_groups (id, question_id, summary, status, families, conflict_note, position) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [group_id, question.id, summary, group_status, sorted(families), note, n],
        )
        con.executemany("UPDATE claims SET group_id = ? WHERE id = ?", [(group_id, rows[i][0]) for i in members])
    return {"claims": len(rows), "groups": len(groups), **counts}
