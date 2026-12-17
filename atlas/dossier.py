import json
import re
from pathlib import Path
from typing import Literal

import duckdb
import numpy as np
from pydantic import BaseModel, Field

from atlas import config, db, dig, embed, llm

GROUP_REF = re.compile(r"^(g\d+|d:[\w.:-]+)$")


class Point(BaseModel):
    heading: str = Field(max_length=120)
    text: str = Field(max_length=800)
    groups: list[str]


class Angle(BaseModel):
    title: str
    pitch: str


class AssumptionCheck(BaseModel):
    assumption: str
    verdict: Literal["supported", "contradicted", "unclear"]
    note: str
    groups: list[str] = Field(default_factory=list)


class FollowUp(BaseModel):
    question: str
    kind: Literal["deeper", "wider", "upstream", "downstream"]


class Dossier(BaseModel):
    answer: str
    answer_groups: list[str]
    points: list[Point] = Field(min_length=3, max_length=14)
    angles: list[Angle] = Field(min_length=1, max_length=3)
    assumption_checks: list[AssumptionCheck] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list, max_length=8)
    follow_ups: list[FollowUp] = Field(default_factory=list, max_length=5)


def workbench() -> Path:
    return db.data_dir() / "workbench"


def point_for(question: dig.Question) -> str | None:
    slug = re.sub(r"[^a-z0-9]+", "-", question.place.lower()).strip("-")
    for point in config.points():
        if point.id == slug or question.place.lower() in point.name.lower():
            return point.id
    return None


def facts_for(con: duckdb.DuckDBPyConnection, point_id: str | None) -> list[tuple[str, str]]:
    if not point_id:
        return []
    return con.execute("SELECT id, text FROM data_facts WHERE point_id = ? ORDER BY id", [point_id]).fetchall()


def groups_for(con: duckdb.DuckDBPyConnection, question_id: str, limit: int) -> list[tuple]:
    return con.execute(
        """
        SELECT position, status, families, summary, conflict_note
        FROM claim_groups
        WHERE question_id = ?
        ORDER BY position
        LIMIT ?
        """,
        [question_id, limit],
    ).fetchall()


def _clean(refs: list[str], known: set[str], dropped: list[str]) -> list[str]:
    kept = []
    for ref in refs:
        ref = ref.strip().strip("[]")
        if ref in known:
            kept.append(ref)
        else:
            dropped.append(ref)
    return kept


def render_md(question: dig.Question, dossier: Dossier, groups: dict[str, tuple], facts: dict[str, str]) -> str:
    def cite(refs: list[str], text: str = "") -> str:
        missing = [r for r in refs if not re.search(rf"\b{re.escape(r)}\b", text)]
        return f" [{', '.join(missing)}]" if missing else ""

    lines = [f"# {question.text}", "", f"Place: {question.place} · question `{question.id}`", "", "## Answer", ""]
    lines += [dossier.answer + cite(dossier.answer_groups, dossier.answer), "", "## Key points", ""]
    for p in dossier.points:
        lines += [f"### {p.heading}", "", p.text + cite(p.groups, p.text), ""]
    lines += ["## Angles", ""] + [f"- **{a.title}**: {a.pitch}" for a in dossier.angles] + [""]
    if dossier.assumption_checks:
        lines += ["## Assumptions", ""]
        lines += [f"- {a.assumption}: **{a.verdict}**. {a.note}{cite(a.groups)}" for a in dossier.assumption_checks]
        lines.append("")
    if dossier.gaps:
        lines += ["## Gaps", ""] + [f"- {g}" for g in dossier.gaps] + [""]
    if dossier.follow_ups:
        lines += ["## Follow-ups", ""] + [f"- ({f.kind}) {f.question}" for f in dossier.follow_ups] + [""]
    lines += ["## Claim groups", ""]
    for gid, (status, families, summary, note) in groups.items():
        lines.append(
            f"- **{gid}** ({status}; {', '.join(families)}): {summary}" + (f" Conflict: {note}" if note else "")
        )
    if facts:
        lines += ["", "## Data facts", ""] + [f"- **d:{fid}**: {text}" for fid, text in facts.items()]
    return "\n".join(lines) + "\n"


def write_dossier(
    con: duckdb.DuckDBPyConnection, question: dig.Question, *, refresh: bool = False, client=None
) -> Path:
    countries = {c.iso2: c.name for c in config.scope().countries}
    point_id = point_for(question)
    facts = dict(facts_for(con, point_id))
    settings = config.settings()
    rows = groups_for(con, question.id, settings["thresholds"]["dossier_max_groups"])
    groups = {f"g{pos}": (status, list(fams or []), summary, note) for pos, status, fams, summary, note in rows}
    variables = {
        "place": question.place,
        "country": countries.get(question.country, question.country),
        "question": question.text,
        "subquestions": "\n".join(f"- {s}" for s in dig.subquestions(con, question.id, ("sub",))) or "- (none)",
        "assumptions": "\n".join(f"- {a}" for a in question.assumptions) or "- (none)",
        "facts": "\n".join(f"- d:{fid}: {text}" for fid, text in facts.items()) or "- (none yet)",
        "groups": "\n".join(
            f"- {gid} [{status}; {', '.join(fams)}] {summary}" + (f" (conflict: {note})" if note else "")
            for gid, (status, fams, summary, note) in groups.items()
        ),
    }
    dossier, run = llm.chat_json(
        con,
        llm.prompt("dossier"),
        variables,
        Dossier,
        step="dossier",
        entity=question.id,
        num_ctx=settings["models"]["num_ctx_draft"],
        refresh=refresh,
        client=client,
    )
    known = set(groups) | {f"d:{fid}" for fid in facts}
    dropped: list[str] = []
    dossier.answer_groups = _clean(dossier.answer_groups, known, dropped)
    for p in dossier.points:
        p.groups = _clean(p.groups, known, dropped)
    for a in dossier.assumption_checks:
        a.groups = _clean(a.groups, known, dropped)
    folder = workbench() / "dossiers"
    folder.mkdir(parents=True, exist_ok=True)
    md_path, json_path = folder / f"{question.id}.md", folder / f"{question.id}.json"
    md_path.write_text(render_md(question, dossier, groups, facts))
    vector = embed.embed(con, [dossier.answer], step="dossier_embed", entity=question.id, client=client)[0]
    payload = {
        "question_id": question.id,
        "question": question.text,
        "place": question.place,
        "point_id": point_id,
        "forces": question.forces,
        "qid": question.qid,
        **dossier.model_dump(mode="json"),
        "groups": {
            gid: {"status": s, "families": f, "summary": t, "conflict_note": n} for gid, (s, f, t, n) in groups.items()
        },
        "facts": facts,
        "dropped_refs": dropped,
        "embedding": [round(x, 6) for x in vector],
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1))
    con.execute(
        "INSERT OR REPLACE INTO dossiers (question_id, point_id, md_path, json_path, run_id) VALUES (?, ?, ?, ?, ?)",
        [
            question.id,
            point_id,
            str(md_path.relative_to(db.data_dir())),
            str(json_path.relative_to(db.data_dir())),
            run.run_id,
        ],
    )
    if dossier.follow_ups:
        con.executemany(
            "INSERT OR REPLACE INTO links (from_id, to_id, kind, status) VALUES (?, ?, ?, 'suggested')",
            [(question.id, f"open:{f.question}", f.kind) for f in dossier.follow_ups],
        )
    suggest_twins(con, question.id)
    return md_path


def suggest_twins(con: duckdb.DuckDBPyConnection, question_id: str, top: int = 10) -> list[str]:
    folder = workbench() / "dossiers"
    dossiers = {p.stem: json.loads(p.read_text()) for p in folder.glob("*.json")}
    me = dossiers.get(question_id)
    if not me or not me.get("embedding"):
        return []
    mine = np.asarray(me["embedding"])
    scored = []
    for other_id, other in dossiers.items():
        if other_id == question_id or other.get("qid") == me.get("qid") or not other.get("embedding"):
            continue
        if not set(other.get("forces") or []) & set(me.get("forces") or []):
            continue
        theirs = np.asarray(other["embedding"])
        scored.append((float(mine @ theirs / (np.linalg.norm(mine) * np.linalg.norm(theirs))), other_id))
    twins = [other_id for _, other_id in sorted(scored, reverse=True)[:top]]
    if twins:
        con.executemany(
            "INSERT OR IGNORE INTO links (from_id, to_id, kind, status) VALUES (?, ?, 'twin', 'suggested')",
            [(question_id, t) for t in twins],
        )
    return twins
