import re
from pathlib import Path

import duckdb
import yaml
from pydantic import BaseModel, Field

from atlas import db, lint, llm, research
from atlas.draft import carry_markers, content_hash
from atlas.http import Http
from atlas.workbench import workbench

LINK = re.compile(r"\]\(note:([a-z0-9-]+)\)")
NUMBERED = re.compile(r"\[c:\s*(\d+(?:\s*,\s*\d+)*)\]")


class NoteClaim(BaseModel):
    claim: str
    url: str
    title: str
    quote: str
    source_kind: str


class Note(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9-]+$")
    title: str
    anchor: str
    claims: list[NoteClaim] = []
    text: str = ""


class Notes(BaseModel):
    notes: list[Note] = Field(max_length=3)


def cite(text: str) -> str:
    """Note claims are loaded as r001, r002… in the order written; the note cites them by that number."""
    text = NUMBERED.sub(lambda m: "[c:" + ",".join(f"r{int(n):03d}" for n in m.group(1).split(",")) + "]", text)
    return carry_markers(text)


def note_path(slug: str) -> Path:
    return workbench() / "notes" / f"{slug}.md"


def existing(con: duckdb.DuckDBPyConnection) -> dict[str, str]:
    rows = con.execute("SELECT slug, path FROM entries WHERE slug LIKE 'note-%'").fetchall()
    out = {}
    for slug, rel in rows:
        path = db.data_dir() / rel
        if path.exists():
            out[slug.removeprefix("note-")] = lint.split_entry(path.read_text())[0].get("title", slug)
    return out


def linked(text: str) -> list[str]:
    return list(dict.fromkeys(LINK.findall(text)))


def link(body: str, anchor: str, slug: str) -> tuple[str, bool]:
    """Wrap the first plain occurrence of the anchor words in a link to the note."""
    at = body.find(anchor)
    if at < 0 or f"](note:{slug})" in body:
        return body, False
    return body[:at] + f"[{anchor}](note:{slug})" + body[at + len(anchor) :], True


def write_notes(
    con: duckdb.DuckDBPyConnection, slug: str, *, refresh: bool = False, client=None, http=None
) -> list[dict]:
    """Find the general mechanisms a story relies on, write a sourced note for each new one, link them in the story."""
    rel = con.execute("SELECT path FROM entries WHERE slug = ?", [slug]).fetchone()[0]
    story_path = db.data_dir() / rel
    text = story_path.read_text()
    front, body = lint.split_entry(text)
    have = existing(con)
    fetcher = research.fetch_command()
    result, _ = llm.chat_json(
        con,
        llm.prompt("notes"),
        {
            "story": f"# {front.get('title', slug)}\n\n{body}",
            "existing": "\n".join(f"- {k}: {v}" for k, v in have.items()) or "- (none yet)",
            "fetch": fetcher,
        },
        Notes,
        step="notes",
        entity=slug,
        refresh=refresh,
        client=client,
        tools=["WebSearch", "WebFetch", "Bash"],
        allowed=["WebSearch", "WebFetch", f"Bash({fetcher}:*)"],
    )
    http = http or Http(cache_dir=db.data_dir() / "cache" / "http")
    report = []
    for note in result.notes:
        if note.slug not in have and note.claims:
            found = [research.Found(**c.model_dump(), topic="mechanism") for c in note.claims]
            kept, rejected = research.check(found, http)
            for position, c in enumerate(found, start=1):
                for k in kept:
                    if k["quote"] == c.quote and k["url"] == c.url:
                        k["position"] = position
            question_id = f"note-{note.slug}"
            research.load(con, question_id, kept, rejected)
            path = note_path(note.slug)
            path.parent.mkdir(parents=True, exist_ok=True)
            front_note = {"title": note.title, "kind": "note", "question_id": question_id}
            note_text = (
                "---\n"
                + yaml.safe_dump(front_note, sort_keys=False, allow_unicode=True, width=1000)
                + f"---\n\n## Note\n\n{cite(note.text.strip())}\n"
            )
            path.write_text(note_text)
            con.execute(
                "INSERT OR REPLACE INTO entries (slug, question_id, status, path, content_hash) "
                "VALUES (?, ?, 'draft', ?, ?)",
                [question_id, question_id, str(path.relative_to(db.data_dir())), content_hash(note_text)],
            )
            have[note.slug] = note.title
            report.append({"slug": note.slug, "new": True, "claims": len(kept), "rejected": len(rejected)})
        elif note.slug in have:
            report.append({"slug": note.slug, "new": False})
        else:
            continue
        body, done = link(body, note.anchor, note.slug)
        report[-1]["linked"] = done
    new_text = text.split("---\n", 2)
    new_text = f"---\n{new_text[1]}---\n{body}"
    if new_text != text:
        story_path.write_text(new_text)
        con.execute("UPDATE entries SET content_hash = ? WHERE slug = ?", [content_hash(new_text), slug])
    return report
