import hashlib
import re
from pathlib import Path
from typing import Literal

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


BARE_MARKER = re.compile(r"\[\s*((?:[grsvx]\d+|d\.[\w.:-]+)(?:\s*,\s*(?:[grsvx]\d+|d\.[\w.:-]+))*)\s*\]")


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


def role_moves() -> str:
    """Extracts from magazine stories, one move each; copyrighted, so they live only in the private workbench."""
    path = workbench() / "role_moves.md"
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


def _save(
    con: duckdb.DuckDBPyConnection, question: dig.Question, slug: str, point_id, text: str, run_id, client=None
) -> Path:
    path = entry_path(slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    recorded = con.execute("SELECT content_hash, path FROM entries WHERE slug = ?", [slug]).fetchone()
    if path.exists() and recorded and recorded[1] != str(path.relative_to(db.data_dir())):
        path.rename(path.with_name(f"{slug}.previous.md"))
    elif path.exists() and content_hash(path.read_text()) != (recorded[0] if recorded else None):
        path = path.with_name(f"{slug}.regenerated.md")
    elif path.exists() and path.read_text() != text:
        votes = compare(con, slug, question.place, plain_entry(path.read_text()), plain_entry(text), client=client)
        if not wins(votes):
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
    questions: list[ReaderQuestion] = Field(min_length=3, max_length=8)


class Why(BaseModel):
    why: str
    ids: list[str]


class Choice(BaseModel):
    title: str = Field(max_length=140)
    open_scene: str
    return_to_scene: str
    whys: list[Why] = Field(min_length=3, max_length=10)
    route: list[str] = Field(min_length=3, max_length=6)
    spine: str
    scale: str
    people: list[str]
    ending: str
    ids: list[str] = Field(min_length=1, max_length=80)
    confusable: list[str]


class Stop(BaseModel):
    quote: str
    kind: Literal["lost", "no_scale", "contradiction", "repeats", "no_answer", "list"]
    missing: str


class ColdRead(BaseModel):
    stops: list[Stop] = Field(max_length=8)


class Answer(BaseModel):
    why: str
    answer: str
    grade: Literal["full", "half", "missing"]


class Answers(BaseModel):
    answers: list[Answer]


class Verdict(BaseModel):
    winner: Literal[1, 2]
    reason: str


def page_text(page: Narrative | Told) -> str:
    sections = [f"## {s.heading}\n\n{s.text}" for s in page.sections]
    questions = [f"**{x.q.strip()}** {x.a.strip()}" for x in page.questions]
    return normalise_markers(
        "\n\n".join([f"# {page.title}", page.dek, page.opening, *sections, f"## {QUESTIONS}", *questions])
    )


def story_text(page: Narrative | Told) -> str:
    """The story alone, as a reader sees it."""
    return plain(page_text(page)).split(f"## {QUESTIONS}")[0].strip()


NOTE_LINK = re.compile(r"\[([^\]]+)\]\(note:[^)]*\)")


def plain(text: str) -> str:
    """The page as a reader sees it: no claim markers, no note links."""
    return NOTE_LINK.sub(r"\1", re.sub(r"[ \t]*" + lint.MARKER.pattern, "", text))


def plain_entry(text: str) -> str:
    front, body = lint.split_entry(text)
    return plain(f"# {front['title']}\n\n{front.get('dek') or ''}\n\n{body.strip()}")


def pick(con, question: dig.Question, variables: dict, *, refresh: bool = False, client=None) -> Choice:
    """The story is decided and its facts are chosen before a word is written."""
    choice, _ = llm.chat_json(
        con, llm.prompt("pick"), variables, Choice, step="pick", entity=question.id, refresh=refresh, client=client
    )
    return choice


def tell(con, question: dig.Question, variables: dict, *, refresh: bool = False, client=None) -> Told:
    """The editor's pass over the whole page, reader questions included."""
    told, _ = llm.chat_json(
        con, llm.prompt("tell"), variables, Told, step="tell", entity=question.id, refresh=refresh, client=client
    )
    return told


def cold_read(con, entity: str, page: str, *, refresh: bool = False, client=None) -> list[Stop]:
    """Where a first-time reader is stopped. The page comes without markers, as the site shows it."""
    read, _ = llm.chat_json(
        con, llm.prompt("cold"), {"page": page}, ColdRead, step="cold", entity=entity, refresh=refresh, client=client
    )
    return read.stops


def unanswered(
    con, entity: str, page: str, whys: list[str], *, refresh: bool = False, client=None
) -> list[tuple[str, Answer]]:
    """The whys a reader who has only the story can't answer with a cause."""
    listed = "\n".join(f"{n}. {why}" for n, why in enumerate(whys, 1))
    read, _ = llm.chat_json(
        con,
        llm.prompt("whys"),
        {"page": page, "whys": listed},
        Answers,
        step="whys",
        entity=entity,
        refresh=refresh,
        client=client,
    )
    if len(read.answers) != len(whys):
        raise ValueError(f"{entity}: {len(read.answers)} answers for {len(whys)} whys")
    return [(why, a) for why, a in zip(whys, read.answers, strict=True) if a.grade != "full"]


def mend(con, question: dig.Question, variables: dict, *, refresh: bool = False, client=None) -> Told:
    mended, _ = llm.chat_json(
        con, llm.prompt("mend"), variables, Told, step="mend", entity=question.id, refresh=refresh, client=client
    )
    return mended


def compare(con, entity: str, place: str, old: str, new: str, *, client=None) -> list[tuple[bool, str]]:
    """Two models read both pages in both orders; each vote says whether the new page won, and why."""
    votes = []
    for step in ("compare", "compare_second"):
        for new_first in (False, True):
            one, two = (new, old) if new_first else (old, new)
            verdict, _ = llm.chat_json(
                con,
                llm.prompt("compare"),
                {"place": place, "one": one, "two": two},
                Verdict,
                step=step,
                entity=entity,
                client=client,
            )
            votes.append(((verdict.winner == 1) == new_first, verdict.reason))
    return votes


def wins(votes: list[tuple[bool, str]]) -> bool:
    return sum(won for won, _ in votes) * 2 > len(votes)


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
    from atlas import verify

    point_id = point_for(question)
    slug = _slug_for(con, question, point_id, slug, take_over_draft)
    countries = {c.iso2: c.name for c in config.scope().countries}
    ids = plans.question_ids(story_plan)
    sheet, not_found = fact_sheet(con, question.id, ids)
    rows = con.execute("SELECT id FROM claim_groups WHERE question_id = ?", [question.id]).fetchall()
    seen = {row[0] for row in rows}
    witnessed = verify.evidence_for(
        con, question.id, sorted(i.removeprefix(f"{question.id}:") for i in seen if i.startswith(f"{question.id}:s"))
    )
    where = {"place": question.place, "country": countries.get(question.country, question.country)}
    facts = {fact_marker(fid): text for fid, text in facts_for(con, point_id)}
    shared = where | {
        "question": question.text,
        "plan": plans.text(story_plan),
        "facts": "\n".join(f"- [c:{marker}] {text}" for marker, text in facts.items()) or "- (none)",
        "example": example_story(),
        "moves": role_moves(),
    }
    choice = pick(con, question, shared | {"sheet": sheet, "scenes": witnessed}, refresh=refresh, client=client)
    wanted = [*choice.ids, *(i for w in choice.whys for i in w.ids)]
    chosen = [i for i in dict.fromkeys(wanted) if f"{question.id}:{i}" in seen]
    if not chosen:
        raise ValueError(f"{question.id}: none of the chosen claim ids exist")
    evidence = verify.evidence_for(con, question.id, chosen)
    story, run = llm.chat_json(
        con,
        llm.prompt("narrative"),
        shared
        | {
            "choice": yaml.safe_dump(choice.model_dump(exclude={"ids"}), sort_keys=False, allow_unicode=True),
            "evidence": evidence,
            "not_found": "\n".join(f"- {i}: {ids[i]}" for i in not_found) or "- (none)",
            "style": style_guide(),
        },
        Narrative,
        step="draft",
        entity=question.id,
        refresh=refresh,
        client=client,
    )
    evidence += "".join(f"\n[{marker}] dataset: {text}" for marker, text in facts.items())
    told = tell(
        con,
        question,
        where
        | {
            "draft": page_text(story),
            "whys": "\n".join(f"- {w.why} ({', '.join(w.ids)})" for w in choice.whys),
            "spine": f"{story.spine}\nThe scene it opens in: {choice.open_scene}\nHow it comes back: "
            f"{choice.return_to_scene}\nThe comparison: {choice.scale}\nThe ending: {choice.ending}",
            "evidence": evidence,
            "example": shared["example"],
            "moves": shared["moves"],
        },
        refresh=refresh,
        client=client,
    )
    whys = [w.why for w in choice.whys]
    stops = cold_read(con, question.id, plain(page_text(told)), refresh=refresh, client=client)
    problems = [f'- {s.kind}: "{s.quote}" {s.missing}' for s in stops]
    left = unanswered(con, question.id, story_text(told), whys, refresh=refresh, client=client)
    problems += [f'- why: "{why}" The story gives only: {a.answer}' for why, a in left]
    if problems:
        told = mend(
            con,
            question,
            where | {"draft": page_text(told), "problems": "\n".join(problems), "evidence": evidence},
            refresh=refresh,
            client=client,
        )
        left = unanswered(con, question.id, story_text(told), whys, refresh=refresh, client=client) if left else []

    def cited(text: str) -> str:
        return carry_markers(normalise_markers(text))

    entry = Draft(
        title=told.title,
        dek=told.dek,
        opening=cited(told.opening),
        sections=[StorySection(heading=s.heading, text=cited(s.text)) for s in told.sections],
        questions=[ReaderQuestion(q=x.q, a=cited(x.a)) for x in told.questions],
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
        "whys": whys,
        "whys_left": [why for why, _ in left],
        "draft_run": run.run_id,
    }
    return _save(con, question, slug, point_id, render(frontmatter, entry), run.run_id, client=client)
