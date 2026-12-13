import re
from dataclasses import dataclass

import duckdb
import numpy as np

from atlas import config, db, dig, embed

HEADING = re.compile(r"^(?:(={2,6})\s*(.+?)\s*\1|(#{1,6})\s+(.+?))\s*$")
SKIP_SECTIONS = {"references", "see also", "external links", "notes", "further reading", "bibliography", "citations"}
MIN_TOKENS = 40


@dataclass(frozen=True)
class Chunk:
    heading: str | None
    text: str
    tokens: int


def count_tokens(text: str) -> int:
    return len(re.findall(r"\w+|[^\w\s]", text))


def sections(text: str) -> list[tuple[str | None, list[str]]]:
    found: list[tuple[str | None, list[str]]] = [(None, [])]
    path: list[tuple[int, str]] = []
    for line in text.splitlines():
        match = HEADING.match(line.strip())
        if match:
            level = len(match.group(1) or match.group(3))
            title = (match.group(2) or match.group(4)).strip("#* ").strip()
            path = [(lvl, t) for lvl, t in path if lvl < level] + [(level, title)]
            found.append((" › ".join(t for _, t in path), []))
        elif line.strip():
            found[-1][1].append(line.strip())
    return [
        (heading, paras)
        for heading, paras in found
        if paras and not (heading and heading.split(" › ")[-1].lower() in SKIP_SECTIONS)
    ]


def _split_long(paragraph: str, size: int, overlap: int) -> list[str]:
    words = paragraph.split()
    step = max(1, size - overlap)
    return [" ".join(words[i : i + size]) for i in range(0, len(words), step) if words[i : i + size]]


def split(text: str, size: int, overlap: int) -> list[Chunk]:
    chunks: list[Chunk] = []
    for heading, paragraphs in sections(text):
        pieces = [
            p
            for para in paragraphs
            for p in (_split_long(para, size, overlap) if count_tokens(para) > size else [para])
        ]
        current: list[str] = []
        fresh = False
        for piece in pieces:
            if current and fresh and count_tokens("\n".join([*current, piece])) > size:
                chunks.append(Chunk(heading, "\n".join(current), count_tokens("\n".join(current))))
                tail: list[str] = []
                for previous in reversed(current):
                    if count_tokens("\n".join([previous, *tail])) > overlap:
                        break
                    tail.insert(0, previous)
                current, fresh = tail, False
            current.append(piece)
            fresh = True
        if current and fresh:
            chunks.append(Chunk(heading, "\n".join(current), count_tokens("\n".join(current))))
    return [c for c in chunks if c.tokens >= MIN_TOKENS]


def _unit(vectors: list[list[float]]) -> np.ndarray:
    matrix = np.asarray(vectors, dtype=np.float32)
    return matrix / np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-12)


def chunk_and_embed(con: duckdb.DuckDBPyConnection, question: dig.Question, *, client=None) -> tuple[int, int]:
    thresholds = config.settings()["thresholds"]
    targets = [question.text, *dig.subquestions(con, question.id, ("sub", "assumption"))]
    target_vectors = _unit(
        embed.embed(con, targets, step="chunk_embed", entity=f"{question.id}:targets", client=client)
    )
    sources = con.execute(
        "SELECT id, title, text_path FROM sources WHERE question_id = ? ORDER BY id", [question.id]
    ).fetchall()
    candidates = []
    for source_id, title, text_path in sources:
        chunks = split((db.data_dir() / text_path).read_text(), thresholds["chunk_tokens"], thresholds["chunk_overlap"])
        if not chunks:
            continue
        texts = [f"{title or ''} — {c.heading or ''}\n\n{c.text}" for c in chunks]
        vectors = embed.embed(con, texts, step="chunk_embed", entity=source_id, client=client)
        scores = (_unit(vectors) @ target_vectors.T).max(axis=1)
        candidates += [
            (source_id, position, chunk, float(score), vector)
            for position, (chunk, score, vector) in enumerate(zip(chunks, scores, vectors, strict=True))
        ]
    ranked = sorted(
        (c for c in candidates if c[3] >= thresholds["chunk_relevance_cosine"]), key=lambda c: c[3], reverse=True
    )
    per_source: dict[str, int] = {}
    kept = []
    for candidate in ranked:
        if per_source.get(candidate[0], 0) < thresholds["chunk_cap_per_source"]:
            per_source[candidate[0]] = per_source.get(candidate[0], 0) + 1
            kept.append(candidate)
    kept = kept[: thresholds["chunk_cap"]]
    con.execute("DELETE FROM chunks WHERE source_id IN (SELECT id FROM sources WHERE question_id = ?)", [question.id])
    if kept:
        con.executemany(
            "INSERT INTO chunks VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (f"{sid}#{pos}", sid, pos, chunk.heading, chunk.text, chunk.tokens, score, vector)
                for sid, pos, chunk, score, vector in kept
            ],
        )
    return len(candidates), len(kept)
