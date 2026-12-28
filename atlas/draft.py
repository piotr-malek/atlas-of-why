import hashlib
import re
from pathlib import Path

import duckdb
import yaml
from pydantic import BaseModel, Field

from atlas import config, db, dig, lint, llm
from atlas.workbench import facts_for, point_for, workbench

OPENING = "Opening"
QUESTIONS = "Questions readers ask"


class ReaderQuestion(BaseModel):
    q: str
    a: str


class StorySection(BaseModel):
    heading: str = Field(description="2 to 7 words, particular to this story", max_length=80)
    text: str


class Draft(BaseModel):
    title: str = Field(max_length=140)
    dek: str
    opening: str
    sections: list[StorySection]
    questions: list[ReaderQuestion] = Field(default_factory=list, max_length=8)
    notice: list[str] = Field(min_length=1, max_length=8)
    open_questions: list[str] = Field(default_factory=list, max_length=8)


BARE_MARKER = re.compile(r"\[\s*((?:[grvx]\d+|d\.[\w.:-]+)(?:\s*,\s*(?:[grvx]\d+|d\.[\w.:-]+))*)\s*\]")


def normalise_markers(text: str) -> str:
    return BARE_MARKER.sub(lambda m: "[c:" + re.sub(r"\s*,\s*", ",", m.group(1)) + "]", text)


def carry_markers(text: str) -> str:
    lines = []
    for line in text.split("\n"):
        cuts = [0, *(m.end() for m in lint.SENTENCE.finditer(line)), len(line)]
        parts = [line[a:b] for a, b in zip(cuts, cuts[1:], strict=False)]
        following = None
        for i in range(len(parts) - 1, -1, -1):
            sentence = parts[i].rstrip()
            if found := lint.MARKER.findall(sentence):
                following = f"[c:{found[-1]}]"
            elif following and sentence and not sentence.rstrip("*").endswith("?") and not lint.NEED.search(sentence):
                parts[i] = f"{sentence} {following}" + parts[i][len(sentence) :]
        lines.append("".join(parts))
    return "\n".join(lines)


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def fact_marker(fact_id: str) -> str:
    return "d." + fact_id.replace(":", ".")


def style_guide() -> str:
    path = config.ROOT / "docs" / "style_guide.md"
    return path.read_text() if path.exists() else "(none yet)"


def example_story() -> str:
    path = workbench() / "example_story.md"
    return path.read_text() if path.exists() else "(none yet)"


def entry_path(slug: str) -> Path:
    return workbench() / "drafts" / f"{slug}.md"


def render(frontmatter: dict, draft: Draft) -> str:
    parts = [(OPENING, draft.opening), *((s.heading.strip(" #"), s.text) for s in draft.sections)]
    body = "\n\n".join(f"## {heading}\n\n{text.strip()}" for heading, text in parts)
    if draft.questions:
        body += f"\n\n## {QUESTIONS}\n\n" + "\n\n".join(f"**{x.q.strip()}** {x.a.strip()}" for x in draft.questions)
    front = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True, width=1000)
    return f"---\n{front}---\n\n{body}\n"


def _slug_for(con: duckdb.DuckDBPyConnection, question: dig.Question, point_id, slug, take_over_draft: bool) -> str:
    owners = dict(con.execute("SELECT slug, question_id FROM entries").fetchall())
    if slug and owners.get(slug, question.id) != question.id:
        status = con.execute("SELECT status FROM entries WHERE slug = ?", [slug]).fetchone()[0]
        if not (take_over_draft and status == "draft"):
            raise ValueError(f"entry {slug} belongs to {owners[slug]}")
    return slug or next(s for s in (point_id, question.id) if s and owners.get(s, question.id) == question.id)


def _save(con: duckdb.DuckDBPyConnection, question: dig.Question, slug: str, point_id, text: str, run_id) -> Path:
    path = entry_path(slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    recorded = con.execute("SELECT content_hash, path FROM entries WHERE slug = ?", [slug]).fetchone()
    if path.exists() and recorded and recorded[1] != str(path.relative_to(db.data_dir())):
        path.rename(path.with_name(f"{slug}.previous.md"))
    elif path.exists() and content_hash(path.read_text()) != (recorded[0] if recorded else None):
        path = path.with_name(f"{slug}.regenerated.md")
    path.write_text(text)
    if path.name == f"{slug}.md":
        previous = con.execute("SELECT question_id, status FROM entries WHERE slug = ?", [slug]).fetchone()
        con.execute(
            "INSERT OR REPLACE INTO entries (slug, question_id, point_id, status, path, content_hash) "
            "VALUES (?, ?, ?, 'draft', ?, ?)",
            [slug, question.id, point_id, str(path.relative_to(db.data_dir())), content_hash(text)],
        )
        con.execute(
            "INSERT INTO entry_events (slug, from_status, to_status, content_hash, reason) "
            "VALUES (?, ?, 'draft', ?, ?)",
            [
                slug,
                previous[1] if previous else None,
                content_hash(text),
                f"draft run {run_id}" + (f" (was {previous[0]})" if previous and previous[0] != question.id else ""),
            ],
        )
    return path


class Figure(BaseModel):
    value: str = Field(description="at most 12 characters, e.g. '~1/3' or '30 days'")
    label: str = Field(description="at most 60 characters")
    claims: list[str]


class Narrative(BaseModel):
    route: list[str] = Field(
        description="the reader's questions in the order they arise, one per section, each with the fact that raises it"
    )
    spine: str = Field(
        description="2-3 sentences: the puzzle, its answer, and what the reader sees differently at the end"
    )
    title: str = Field(max_length=140)
    dek: str
    opening: str
    sections: list[StorySection] = Field(min_length=3, max_length=6)
    questions: list[ReaderQuestion]
    figures: list[Figure]
    notice: list[str]
    open_questions: list[str]


class Told(BaseModel):
    title: str = Field(max_length=140)
    dek: str
    opening: str
    sections: list[StorySection] = Field(min_length=3, max_length=6)


def story_text(title: str, dek: str, opening: str, sections: list[StorySection]) -> str:
    return "\n\n".join([f"# {title}", dek, opening, *(f"## {s.heading}\n\n{s.text}" for s in sections)])


def tell(
    con: duckdb.DuckDBPyConnection,
    question: dig.Question,
    story: Narrative,
    country: str,
    *,
    refresh: bool = False,
    client=None,
) -> Told:
    """The editor's pass: the same story, shorter and told aloud, from the claims the draft already uses."""
    from atlas import verify

    text = normalise_markers(story_text(story.title, story.dek, story.opening, story.sections))
    answers = normalise_markers(" ".join(x.a for x in story.questions))
    refs = list(dict.fromkeys(lint.markers(text) + lint.markers(answers)))
    told, _ = llm.chat_json(
        con,
        llm.prompt("tell"),
        {
            "place": question.place,
            "country": country,
            "draft": text,
            "evidence": verify.evidence_for(con, question.id, refs),
            "example": example_story(),
        },
        Told,
        step="tell",
        entity=question.id,
        refresh=refresh,
        client=client,
    )
    return told


def fact_sheet(
    con: duckdb.DuckDBPyConnection, question_id: str, ids: dict[str, str], prefix: str = "r"
) -> tuple[str, list[str]]:
    """Claims grouped under the plan question each answers; returns the sheet and the ids no claim answers."""
    rows = con.execute(
        """
        SELECT g.id, g.summary, g.families, g.answers, any_value(s.url)
        FROM claim_groups AS g
        LEFT JOIN claims AS cl ON cl.group_id = g.id
        LEFT JOIN chunks AS ch ON ch.id = cl.chunk_id
        LEFT JOIN sources AS s ON s.id = ch.source_id
        WHERE g.question_id = ? AND g.id LIKE ?
        GROUP BY g.id, g.summary, g.families, g.answers, g.position
        ORDER BY g.position
        """,
        [question_id, f"{question_id}:{prefix}%"],
    ).fetchall()
    by_id: dict[str, list[str]] = {}
    for gid, summary, families, answers, url in rows:
        host = url.split("/")[2] if url and "//" in url else ""
        line = f"  - {gid.removeprefix(question_id + ':')} [{', '.join(families or [])}, {host}] {summary}"
        for a in [a for a in (answers or []) if a in ids] or ["context"]:
            by_id.setdefault(a, []).append(line)
    out = []
    for qid, q in ids.items():
        out.append(f"{qid}: {q}")
        out += by_id.get(qid, ["  - (no source answers this)"])
    out.append("context and glosses:")
    out += by_id.get("context", ["  - (none)"])
    return "\n".join(out), [qid for qid in ids if qid not in by_id]


def write_story(
    con: duckdb.DuckDBPyConnection,
    question: dig.Question,
    story_plan,
    *,
    slug: str | None = None,
    refresh: bool = False,
    take_over_draft: bool = False,
    client=None,
) -> Path:
    from atlas import plan as plans

    point_id = point_for(question)
    slug = _slug_for(con, question, point_id, slug, take_over_draft)
    countries = {c.iso2: c.name for c in config.scope().countries}
    ids = plans.question_ids(story_plan)
    sheet, not_found = fact_sheet(con, question.id, ids)
    country = countries.get(question.country, question.country)
    facts = facts_for(con, point_id)
    story, run = llm.chat_json(
        con,
        llm.prompt("narrative"),
        {
            "question": question.text,
            "place": question.place,
            "country": country,
            "plan": plans.text(story_plan),
            "sheet": sheet,
            "facts": "\n".join(f"- [c:{fact_marker(fid)}] {text}" for fid, text in facts) or "- (none)",
            "not_found": "\n".join(f"- {i}: {ids[i]}" for i in not_found) or "- (none)",
            "style": style_guide(),
            "example": example_story(),
        },
        Narrative,
        step="draft",
        entity=question.id,
        refresh=refresh,
        client=client,
    )
    told = tell(con, question, story, country, refresh=refresh, client=client)

    def cited(text: str) -> str:
        return carry_markers(normalise_markers(text))

    entry = Draft(
        title=told.title,
        dek=told.dek,
        opening=cited(told.opening),
        sections=[StorySection(heading=s.heading, text=cited(s.text)) for s in told.sections],
        questions=[ReaderQuestion(q=x.q, a=cited(x.a)) for x in story.questions[:8]],
        notice=[normalise_markers(n) for n in story.notice[:8]],
        open_questions=story.open_questions[:8],
    )
    point = next((p for p in config.points() if p.id == point_id), None)
    frontmatter = {
        "title": entry.title,
        "dek": entry.dek,
        "question_id": question.id,
        "season": "s01",
        "system": question.system_id or "",
        "forces": question.forces[:3],
        "point_id": point_id,
        "pin": {"lat": point.pin.lat, "lon": point.pin.lon} if point else None,
        "figures": [f.model_dump() for f in story.figures if len(f.value) <= 12 and len(f.label) <= 60][:4],
        "notice": entry.notice,
        "open_questions": entry.open_questions,
        "threads": {"deeper": [], "wider": [], "upstream": [], "downstream": []},
        "spine": story.spine,
        "route": story.route,
        "draft_run": run.run_id,
    }
    return _save(con, question, slug, point_id, render(frontmatter, entry), run.run_id)
