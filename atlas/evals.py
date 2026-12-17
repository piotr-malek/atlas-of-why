import json
import random
from datetime import date
from pathlib import Path

import duckdb
import numpy as np
import yaml

from atlas import config, embed, llm, verify
from atlas.dossier import workbench

EVALS = config.ROOT / "evals"
DIG_STEPS = [
    "expand",
    "gather",
    "chunk_embed",
    "extract",
    "consolidate_embed",
    "consolidate",
    "dossier_embed",
    "dossier",
]


def gold(slug: str) -> dict:
    return json.loads((EVALS / "gold" / slug / "claims.json").read_text())


def _unit(vectors) -> np.ndarray:
    m = np.asarray(vectors, dtype=float)
    return m / np.linalg.norm(m, axis=1, keepdims=True)


def best_matches(gold_vectors, found_vectors) -> np.ndarray:
    if len(found_vectors) == 0:
        return np.zeros(len(gold_vectors))
    return (_unit(gold_vectors) @ _unit(found_vectors).T).max(axis=1)


def claim_recall(con: duckdb.DuckDBPyConnection, slug: str, question_id: str, *, client=None) -> dict:
    threshold = config.settings()["evals"]["recall_cosine"]
    claims = gold(slug)["claims"]
    gold_vectors = embed.embed(con, [c["claim"] for c in claims], step="eval_recall", entity=slug, client=client)
    dossier = json.loads(_dossier_json(con, question_id).read_text())
    dossier_groups = set(dossier["groups"])
    cited_groups = set(dossier["answer_groups"])
    for part in dossier["points"] + dossier["assumption_checks"]:
        cited_groups |= set(part["groups"])
    rows = con.execute(
        "SELECT group_id, embedding FROM claims WHERE question_id = ? AND embedding IS NOT NULL", [question_id]
    ).fetchall()
    in_dossier = [v for g, v in rows if g and g.split(":")[-1] in dossier_groups]
    to_dossier = best_matches(gold_vectors, in_dossier)
    to_cited = best_matches(gold_vectors, [v for g, v in rows if g and g.split(":")[-1] in cited_groups])
    to_any = best_matches(gold_vectors, [v for _, v in rows])
    return {
        "eval": "gold_claim_recall",
        "slug": slug,
        "question_id": question_id,
        "threshold": threshold,
        "gold_claims": len(claims),
        "pipeline_claims": len(rows),
        "dossier_claims": len(in_dossier),
        "recall_cited": float((to_cited >= threshold).mean()),
        "recall_dossier": float((to_dossier >= threshold).mean()),
        "recall_extracted": float((to_any >= threshold).mean()),
        "missed": [c["id"] for c, s in zip(claims, to_dossier, strict=True) if s < threshold],
        "scores": {c["id"]: round(float(s), 3) for c, s in zip(claims, to_dossier, strict=True)},
    }


def _dossier_json(con: duckdb.DuckDBPyConnection, question_id: str) -> Path:
    from atlas import db

    row = con.execute("SELECT json_path FROM dossiers WHERE question_id = ?", [question_id]).fetchone()
    if not row:
        raise KeyError(f"no dossier for {question_id}")
    return db.data_dir() / row[0]


def _judge(con, title: str, sentence: str, evidence: str, entity: str, client) -> str:
    verdict, _ = llm.chat_json(
        con,
        llm.prompt("verify"),
        {"title": title, "sentence": sentence, "evidence": evidence},
        verify.Verdict,
        step="eval",
        entity=entity,
        client=client,
    )
    return verdict.verdict


def extraction_precision(
    con: duckdb.DuckDBPyConnection, question_id: str, *, sample: int = 30, seed: int = 1, client=None
) -> dict:
    rows = con.execute(
        "SELECT id, text, source_span FROM claims WHERE question_id = ? ORDER BY id", [question_id]
    ).fetchall()
    picked = random.Random(seed).sample(rows, min(sample, len(rows)))
    verdicts = {
        claim_id: _judge(con, question_id, text, f'"{" ".join(span.split())}"', f"precision:{claim_id}", client)
        for claim_id, text, span in picked
    }
    supported = sum(v == "supported" for v in verdicts.values())
    return {
        "eval": "extraction_precision",
        "question_id": question_id,
        "sample": len(picked),
        "seed": seed,
        "supported": supported,
        "precision": supported / len(picked) if picked else 0.0,
        "verdicts": verdicts,
    }


def gold_evidence(slug: str, refs: list[str]) -> str:
    claims = {c["id"]: c for c in gold(slug)["claims"]}
    lines = []
    for ref in refs:
        c = claims.get(ref)
        if c is None:
            lines.append(f"[{ref}] (not found)")
            continue
        quote = c["quote_en"] or c["quote"]
        lines.append(f'[{ref}] {c["claim"]}\n    - source quote: "{" ".join(quote.split())}"')
    return "\n".join(lines) or "(no evidence cited)"


def verify_sensitivity(con: duckdb.DuckDBPyConnection, slug: str, *, client=None) -> dict:
    plants = yaml.safe_load((workbench() / "evals" / "plants" / f"{slug}.yaml").read_text())["plants"]
    title = gold(slug)["question"]
    rows = []
    for p in plants:
        evidence = gold_evidence(slug, p["refs"])
        rows.append(
            {
                "id": p["id"],
                "error": p["error"],
                "planted": _judge(con, title, p["planted"], evidence, f"plant:{slug}:{p['id']}", client),
                "original": _judge(con, title, p["original"], evidence, f"original:{slug}:{p['id']}", client),
            }
        )
    flagged = sum(r["planted"] in ("unsupported", "partly") for r in rows)
    clean = sum(r["original"] == "supported" for r in rows)
    return {
        "eval": "verify_sensitivity",
        "slug": slug,
        "plants": len(rows),
        "flagged": flagged,
        "originals_supported": clean,
        "rows": rows,
    }


def runtime(con: duckdb.DuckDBPyConnection, question_id: str) -> dict:
    rows = con.execute(
        """
        SELECT step, sum(duration_s), count(*)
        FROM runs
        WHERE status = 'ok' AND list_contains(?, step) AND (entity = ? OR entity LIKE ? || ':%')
        GROUP BY 1
        """,
        [DIG_STEPS, question_id, question_id],
    ).fetchall()
    per_step = {step: round(seconds or 0.0) for step, seconds, _ in rows}
    return {
        "eval": "runtime",
        "question_id": question_id,
        "minutes": round(sum(per_step.values()) / 60, 1),
        "seconds_by_step": per_step,
    }


def write_result(result: dict) -> Path:
    folder = EVALS / "results"
    folder.mkdir(parents=True, exist_ok=True)
    name = "-".join(str(result[k]) for k in ("eval", "slug", "question_id") if k in result)
    path = folder / f"{name}.json"
    path.write_text(json.dumps({"date": date.today().isoformat(), **result}, ensure_ascii=False, indent=1) + "\n")
    return path
