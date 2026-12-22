import json
from pathlib import Path

import duckdb
import yaml
from pydantic import BaseModel, Field

from atlas import config, dig, draft, entries, gather, lint, llm, read, research
from atlas.http import Http
from atlas.workbench import facts_for, workbench

QUESTIONS = {
    "v1": "What can a visitor see or watch there: sights, daily work, boats, markets, viewpoints, walks?",
    "v2": "Where exactly is it, and how far is it from the nearest city or town?",
    "v3": "How do visitors get there: road, rail, metro, bus, boat, nearest airport or station, travel time?",
    "v4": "When is the best time to visit, and how does the place look in each season?",
    "v5": "What practical rules apply: entry fees, permits, opening hours, guides, boat hire, safety, etiquette?",
    "v6": "When in the day or the year does the work or event a visitor comes to see happen?",
}
FIELDS = ("see", "getting_there", "best_time", "good_to_know")
MAX_VOYAGE_PAGES = 3


class Place(BaseModel):
    name: str
    region: str
    country: str


class Block(BaseModel):
    place: Place
    see: str | None = Field(description="20-45 words, cited")
    getting_there: str | None = Field(description="15-40 words, cited")
    best_time: str | None = Field(description="15-40 words, cited")
    good_to_know: str | None = Field(default=None, description="10-30 words, cited, or null")


class Now(BaseModel):
    low: str | None = Field(description="8-30 words, cited, or null")
    usual: str | None = Field(description="8-30 words, cited, or null")
    high: str | None = Field(description="8-30 words, cited, or null")


NOW_QUERY = (
    "How the place looks and what changes for people when the river or lake is lower or higher than usual for the "
    "season: floods, dry channels, salt water, boats, fields, ponds, sluices and barriers."
)


def research_path(question_id: str) -> Path:
    return workbench() / "research" / f"{question_id}.visit.json"


def pages(con: duckdb.DuckDBPyConnection, question: dig.Question, http: Http, *, title: str, client=None):
    """Wikivoyage for the place and the places it belongs to, its English Wikipedia article, and Sonnet's leads."""
    ctx = gather.Context(http=http, question=question)
    country = next(c.name for c in config.scope().countries if c.iso2 == question.country)
    out: list[read.Page] = []
    for doc in gather.wikivoyage_docs(ctx):
        if len(out) >= MAX_VOYAGE_PAGES:
            break
        if (doc.title or "").split("/")[0] != country:
            out.append(read.Page(url=doc.url, title=doc.title, text=doc.text, family=doc.family))
    main = next(gather.wikipedia_docs(ctx), None)
    if main:
        out.append(read.Page(url=main.url, title=main.title, text=main.text, family=main.family))
    leads, _ = llm.chat_json(
        con,
        llm.prompt("visit_find"),
        {
            "place": question.place,
            "country": country,
            "title": title,
            "questions": "\n".join(f"{k}: {q}" for k, q in QUESTIONS.items()),
        },
        read.Leads,
        step="visit_find",
        entity=question.id,
        client=client or llm.ClaudeCode(),
        tools=["WebSearch"],
        allowed=["WebSearch"],
    )
    return out + [read.Page(url=lead.url, title=lead.title) for lead in leads.leads]


def research_visit(
    con: duckdb.DuckDBPyConnection,
    question: dig.Question,
    *,
    title: str,
    http: Http,
    refresh: bool = False,
    client=None,
    reader=None,
    progress=None,
) -> dict:
    """Gemma reads the visitor pages for QUESTIONS; the claims load as v001… beside the story's own."""
    path = research_path(question.id)
    if path.exists() and not refresh:
        saved = json.loads(path.read_text())
        research.load(con, question.id, saved["kept"], [], prefix="v")
        return {"pages": len(saved["pages"]), "claims": len(saved["kept"]), "cached": True}
    found = pages(con, question, http, title=title, client=client)
    kept, rejected = read.read(
        con, question, None, found, http=http, client=reader, progress=progress, asks=QUESTIONS, topic="visit"
    )
    sights = {read.host(c["url"]) for c in kept if "v1" in c["answers"]}
    if len(sights) < config.settings()["gaps"]["visit_min_hosts"]:
        extra, extra_rejected, urls = read.more(
            con,
            question,
            {"v1": QUESTIONS["v1"] + " Name each place."},
            {p.url for p in found},
            entity=f"{question.id}:visit",
            title=title,
            http=http,
            topic="visit",
            client=client,
            reader=reader,
            progress=progress,
        )
        kept, rejected = kept + extra, rejected + extra_rejected
        found += [read.Page(url=u) for u in urls]
    research.load(con, question.id, kept, [], prefix="v")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"pages": [p.url for p in found], "kept": kept, "rejected": rejected}, ensure_ascii=False, indent=1)
    )
    return {"pages": len({p.url for p in found}), "claims": len(kept)}


def with_block(text: str, block: Block, run_id) -> str:
    """The entry with place and visit set in its front matter, after the pin; the body is kept byte for byte."""
    _, front_text, body = text.split("---\n", 2)
    front = yaml.safe_load(front_text) or {}
    fields = {k: draft.carry_markers(draft.normalise_markers(v)) for k in FIELDS if (v := getattr(block, k))}
    out: dict = {}
    for key, value in front.items():
        if key in ("place", "visit", "visit_run"):
            continue
        out[key] = value
        if key == "pin":
            out |= {"place": block.place.model_dump(), "visit": fields, "visit_run": run_id}
    if "place" not in out:
        out |= {"place": block.place.model_dump(), "visit": fields, "visit_run": run_id}
    return "---\n" + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=1000) + "---\n" + body


def write_visit(con: duckdb.DuckDBPyConnection, slug: str, *, refresh: bool = False, client=None) -> Path:
    entry = entries.get(con, slug)
    question = dig.load(con, entry.question_id)
    text = entry.path.read_text()
    front, body = lint.split_entry(text)
    opening = next((t for name, t in lint.sections(body) if name == draft.SECTIONS["opening"]), "")
    sheet, _ = draft.fact_sheet(con, question.id, QUESTIONS, prefix="v")
    countries = {c.iso2: c.name for c in config.scope().countries}
    block, run = llm.chat_json(
        con,
        llm.prompt("visit"),
        {
            "place": question.place,
            "country": countries.get(question.country, question.country),
            "title": front.get("title", ""),
            "dek": front.get("dek", ""),
            "spine": front.get("spine", ""),
            "opening": lint.MARKER.sub("", opening).strip(),
            "sheet": sheet,
            "facts": "\n".join(f"- [c:{draft.fact_marker(fid)}] {t}" for fid, t in facts_for(con, entry.point_id))
            or "- (none)",
        },
        Block,
        step="visit",
        entity=slug,
        refresh=refresh,
        client=client,
    )
    entry.path.write_text(with_block(text, block, run.run_id))
    return entry.path


def now_claims(con: duckdb.DuckDBPyConnection, question_id: str, slug: str, top: int) -> str:
    import numpy as np

    from atlas import embed

    rows = con.execute(
        """
        SELECT g.id, g.summary, g.families, any_value(s.url)
        FROM claim_groups AS g
        LEFT JOIN claims AS cl ON cl.group_id = g.id
        LEFT JOIN chunks AS ch ON ch.id = cl.chunk_id
        LEFT JOIN sources AS s ON s.id = ch.source_id
        WHERE g.question_id = ?
        GROUP BY g.id, g.summary, g.families, g.position
        ORDER BY g.position
        """,
        [question_id],
    ).fetchall()
    if not rows:
        return "- (none)"
    vectors = np.array(embed.embed(con, [NOW_QUERY] + [r[1] for r in rows], step="now_rank", entity=slug))
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    best = sorted(np.argsort(-(vectors[1:] @ vectors[0]))[:top])
    lines = []
    for i in best:
        gid, summary, families, url = rows[i]
        host = url.split("/")[2] if url and "//" in url else ""
        lines.append(f"- {gid.removeprefix(question_id + ':')} [{', '.join(families or [])}, {host}] {summary}")
    return "\n".join(lines)


def with_now(text: str, now: Now) -> str:
    _, front_text, body = text.split("---\n", 2)
    front = yaml.safe_load(front_text) or {}
    visit = {k: v for k, v in (front.get("visit") or {}).items() if not k.startswith("now_")}
    for level in ("low", "usual", "high"):
        if value := getattr(now, level):
            visit[f"now_{level}"] = draft.carry_markers(draft.normalise_markers(value))
    front["visit"] = visit
    return "---\n" + yaml.safe_dump(front, sort_keys=False, allow_unicode=True, width=1000) + "---\n" + body


def write_now(con: duckdb.DuckDBPyConnection, slug: str, *, refresh: bool = False, client=None) -> Path:
    """Sonnet writes what low, usual and high water mean here, from the claims closest to that question."""
    entry = entries.get(con, slug)
    question = dig.load(con, entry.question_id)
    text = entry.path.read_text()
    front, body = lint.split_entry(text)
    countries = {c.iso2: c.name for c in config.scope().countries}
    now, _ = llm.chat_json(
        con,
        llm.prompt("now"),
        {
            "place": question.place,
            "country": countries.get(question.country, question.country),
            "title": front.get("title", ""),
            "spine": front.get("spine", ""),
            "story": "\n\n".join(
                f"{name}:\n{part}"
                for name, part in lint.sections(body)
                if name in ("Land and water", "People", "Change")
            )
            or "(none)",
            "claims": now_claims(con, question.id, slug, config.settings()["entry"]["now_claims"]),
            "facts": "\n".join(f"- [c:{draft.fact_marker(fid)}] {t}" for fid, t in facts_for(con, entry.point_id))
            or "- (none)",
        },
        Now,
        step="now",
        entity=slug,
        refresh=refresh,
        client=client,
    )
    entry.path.write_text(with_now(text, now))
    return entry.path
