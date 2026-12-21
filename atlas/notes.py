import re
from pathlib import Path

import duckdb
import yaml
from pydantic import BaseModel, Field

from atlas import config, db, dig, embed, lint, llm, read, research
from atlas.draft import carry_markers, content_hash
from atlas.http import Http
from atlas.workbench import workbench

LINK = re.compile(r"\]\(note:([a-z0-9-]+)\)")
NUMBERED = re.compile(r"\[c:\s*(\d+(?:\s*,\s*\d+)*)\]")


class Planned(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9-]+$")
    title: str
    anchor: str
    story_form: str = ""
    questions: list[str] = []
    wikipedia: list[str] = []
    leads: list[read.Lead] = []


class Plans(BaseModel):
    notes: list[Planned] = Field(max_length=3)


class Written(BaseModel):
    text: str
    covers: str = ""


def cite(text: str) -> str:
    """Note claims are loaded as r001, r002… in the order written; the note cites them by that number."""
    text = NUMBERED.sub(lambda m: "[c:" + ",".join(f"r{int(n):03d}" for n in m.group(1).split(",")) + "]", text)
    return carry_markers(text)


def note_path(slug: str) -> Path:
    return workbench() / "notes" / f"{slug}.md"


def covers_path() -> Path:
    return workbench() / "note_covers.yaml"


def covers() -> dict[str, str]:
    """Kept outside the note files so adding one does not change an approved note's hash."""
    path = covers_path()
    return (yaml.safe_load(path.read_text()) or {}) if path.exists() else {}


def existing(con: duckdb.DuckDBPyConnection) -> dict[str, str]:
    """slug -> "title: covers" for every note on disk."""
    rows = con.execute("SELECT slug, path FROM entries WHERE slug LIKE 'note-%'").fetchall()
    lines = covers()
    out = {}
    for slug, rel in rows:
        path = db.data_dir() / rel
        if path.exists():
            name = slug.removeprefix("note-")
            title = lint.split_entry(path.read_text())[0].get("title", slug)
            out[name] = f"{title}: {lines[name]}" if lines.get(name) else title
    return out


def match(con, planned: Planned, have: dict[str, str], story: str, reader=None) -> tuple[str, float] | None:
    """The existing note closest in meaning to a planned one, if it is close enough to reuse instead."""
    if not have:
        return None
    slugs = list(have)
    vectors = embed.embed(
        con,
        [f"{planned.title} {planned.story_form}"] + [have[s] for s in slugs],
        step="notes_match",
        entity=story,
        client=reader,
    )
    lengths = [sum(x * x for x in v) ** 0.5 or 1 for v in vectors]
    scores = [
        sum(a * b for a, b in zip(vectors[0], v, strict=True)) / (lengths[0] * n)
        for v, n in zip(vectors[1:], lengths[1:], strict=True)
    ]
    best = max(range(len(slugs)), key=scores.__getitem__)
    return (slugs[best], scores[best]) if scores[best] >= config.settings()["notes"]["reuse_cosine"] else None


def linked(text: str) -> list[str]:
    return list(dict.fromkeys(LINK.findall(text)))


def link(body: str, anchor: str, slug: str) -> tuple[str, bool]:
    """Wrap the first plain occurrence of the anchor words in a link to the note."""
    at = body.find(anchor)
    if at < 0 or f"](note:{slug})" in body:
        return body, False
    return body[:at] + f"[{anchor}](note:{slug})" + body[at + len(anchor) :], True


def save_note(con: duckdb.DuckDBPyConnection, slug: str, title: str, text: str, line: str = "") -> None:
    question_id = f"note-{slug}"
    path = note_path(slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    front_note = {"title": title, "kind": "note", "question_id": question_id}
    note_text = (
        "---\n"
        + yaml.safe_dump(front_note, sort_keys=False, allow_unicode=True, width=1000)
        + f"---\n\n## Note\n\n{cite(text.strip())}\n"
    )
    path.write_text(note_text)
    if line:
        lines = covers() | {slug: line}
        covers_path().write_text(yaml.safe_dump(lines, sort_keys=True, allow_unicode=True, width=1000))
    con.execute(
        "INSERT OR REPLACE INTO entries (slug, question_id, status, path, content_hash) VALUES (?, ?, 'draft', ?, ?)",
        [question_id, question_id, str(path.relative_to(db.data_dir())), content_hash(note_text)],
    )


def read_by_gemma(con, story: str, have: dict[str, str], slug: str, refresh: bool, client, http, reader) -> list[dict]:
    """Sonnet only searches; gemma reads the pages and code checks every quote; Sonnet writes from those claims."""
    plans, _ = llm.chat_json(
        con,
        llm.prompt("notes_find"),
        {"story": story, "existing": _existing_list(have)},
        Plans,
        step="notes_find",
        entity=slug,
        refresh=refresh,
        client=client or llm.ClaudeCode(),
        tools=["WebSearch"],
        allowed=["WebSearch"],
    )
    out = []
    for note in plans.notes:
        row = {"slug": note.slug, "title": note.title, "anchor": note.anchor}
        if note.slug in have:
            out.append(row | {"new": False})
            continue
        if not note.questions:
            continue
        if found := match(con, note, have, slug, reader):
            out.append(row | {"slug": found[0], "new": False, "matched": note.slug, "cosine": round(found[1], 3)})
            continue
        question_id = f"note-{note.slug}"
        question = dig.Question(question_id, "", None, note.title, "", [], [], "", "", None)
        asks = {f"n{i}": q for i, q in enumerate(note.questions, start=1)}
        pages = [read.Page(url=f"https://en.wikipedia.org/wiki/{t.replace(' ', '_')}") for t in note.wikipedia]
        pages += [read.Page(url=lead.url, title=lead.title) for lead in note.leads]
        kept, rejected = read.read(con, question, None, pages, http=http, client=reader, asks=asks, topic="mechanism")
        kept = balanced(kept, list(asks), config.settings()["notes"]["max_claims"])
        if len(kept) < config.settings()["notes"]["min_claims"]:
            out.append(row | {"new": False, "skipped": f"{len(kept)} claims"})
            continue
        research.load(con, question_id, kept, rejected)
        written, _ = llm.chat_json(
            con,
            llm.prompt("notes_write"),
            {
                "title": note.title,
                "form": note.story_form or "(as the questions put it)",
                "questions": "\n".join(f"- {q}" for q in note.questions),
                "claims": "\n".join(
                    f'r{n:03d}: {c["claim"]}\n    "{" ".join(c["span"].split())}"' for n, c in enumerate(kept, start=1)
                ),
            },
            Written,
            step="notes_write",
            entity=question_id,
            refresh=refresh,
            client=client,
        )
        save_note(con, note.slug, note.title, written.text, written.covers)
        out.append(row | {"new": True, "claims": len(kept), "rejected": len(rejected)})
    return out


def balanced(kept: list[dict], ids: list[str], limit: int) -> list[dict]:
    """At most limit claims, taken in turn from each question so no question crowds out the others."""
    queues = [[c for c in kept if q in c["answers"]] for q in ids]
    queues.append([c for c in kept if not set(c["answers"]) & set(ids)])
    out: list[dict] = []
    while len(out) < limit and any(queues):
        for queue in queues:
            while queue and queue[0] in out:
                queue.pop(0)
            if queue and len(out) < limit:
                out.append(queue.pop(0))
    return out


def _existing_list(have: dict[str, str]) -> str:
    return "\n".join(f"- {k}: {v}" for k, v in have.items()) or "- (none yet)"


def write_notes(
    con: duckdb.DuckDBPyConnection, slug: str, *, refresh: bool = False, client=None, http=None, reader=None
) -> list[dict]:
    """Find the general mechanisms a story relies on, write a sourced note for each new one, link them in the story."""
    rel = con.execute("SELECT path FROM entries WHERE slug = ?", [slug]).fetchone()[0]
    story_path = db.data_dir() / rel
    text = story_path.read_text()
    front, body = lint.split_entry(text)
    story = f"# {front.get('title', slug)}\n\n{body}"
    have = existing(con)
    http = http or Http(cache_dir=db.data_dir() / "cache" / "http")
    report = read_by_gemma(con, story, have, slug, refresh, client, http, reader)
    for row in report:
        if row.get("skipped"):
            continue
        body, row["linked"] = link(body, row.pop("anchor"), row["slug"])
        row.pop("title", None)
    new_text = text.split("---\n", 2)
    new_text = f"---\n{new_text[1]}---\n{body}"
    if new_text != text:
        story_path.write_text(new_text)
        con.execute("UPDATE entries SET content_hash = ? WHERE slug = ?", [content_hash(new_text), slug])
    return report
