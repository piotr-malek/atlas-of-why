import hashlib
import json
import re
from pathlib import Path

import duckdb
import yaml
from pydantic import BaseModel, Field

from atlas import config, db, dig, lint, llm
from atlas.dossier import workbench

SECTIONS = {"opening": "Opening", "land_and_water": "Land and water", "people": "People", "change": "Change"}


class Draft(BaseModel):
    title: str = Field(max_length=140)
    dek: str
    opening: str
    land_and_water: str
    people: str
    change: str
    notice: list[str] = Field(min_length=1, max_length=8)


BARE_MARKER = re.compile(r"\[\s*((?:g\d+|d\.[\w.:-]+)(?:\s*,\s*(?:g\d+|d\.[\w.:-]+))*)\s*\]")


def normalise_markers(text: str) -> str:
    return BARE_MARKER.sub(lambda m: "[c:" + re.sub(r"\s*,\s*", ",", m.group(1)) + "]", text)


def short_sections(draft: Draft) -> list[tuple[str, int, int]]:
    rules = config.settings()["entry"]
    out = []
    for key, name in SECTIONS.items():
        least = rules[f"{key}_words"][0]
        if (n := lint.words(getattr(draft, key))) < least:
            out.append((name, n, least))
    return out


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def fact_marker(fact_id: str) -> str:
    return "d." + fact_id.replace(":", ".")


def style_guide() -> str:
    path = config.ROOT / "docs" / "style_guide.md"
    return path.read_text() if path.exists() else "(none yet)"


def gold_example(exclude_point: str | None) -> str:
    for path in sorted((workbench() / "gold").glob("*/entry.md")):
        if path.parent.name != exclude_point:
            return path.read_text()
    return "(none yet)"


def entry_path(slug: str) -> Path:
    return workbench() / "drafts" / f"{slug}.md"


def render(frontmatter: dict, draft: Draft) -> str:
    body = "\n\n".join(f"## {name}\n\n{getattr(draft, key).strip()}" for key, name in SECTIONS.items())
    front = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True, width=1000)
    return f"---\n{front}---\n\n{body}\n"


def write_draft(
    con: duckdb.DuckDBPyConnection,
    question: dig.Question,
    *,
    angle: int = 0,
    slug: str | None = None,
    refresh: bool = False,
    client=None,
) -> Path:
    dossier = json.loads((workbench() / "dossiers" / f"{question.id}.json").read_text())
    point_id = dossier.get("point_id")
    owners = dict(con.execute("SELECT slug, question_id FROM entries").fetchall())
    if slug and owners.get(slug, question.id) != question.id:
        raise ValueError(f"entry {slug} belongs to {owners[slug]}")
    slug = slug or next(s for s in (point_id, question.id) if s and owners.get(s, question.id) == question.id)
    countries = {c.iso2: c.name for c in config.scope().countries}
    chosen = dossier["angles"][min(angle, len(dossier["angles"]) - 1)]
    points = "\n".join(
        f"- {p['heading']}: {normalise_markers(p['text'])} [c:{','.join(p['groups'])}]" for p in dossier["points"]
    )
    variables = {
        "question": question.text,
        "place": question.place,
        "country": countries.get(question.country, question.country),
        "angle": f"{chosen['title']}: {chosen['pitch']}",
        "dossier": f"Answer: {dossier['answer']}\n{points}",
        "groups": "\n".join(f"- {gid} [{g['status']}] {g['summary']}" for gid, g in dossier["groups"].items()),
        "facts": "\n".join(f"- [c:{fact_marker(fid)}] {text}" for fid, text in dossier["facts"].items()) or "- (none)",
        "style": style_guide(),
        "example": gold_example(point_id),
    }
    settings = config.settings()["models"]
    variables["feedback"] = ""
    draft, run = llm.chat_json(
        con,
        llm.prompt("draft"),
        variables,
        Draft,
        step="draft",
        entity=f"{question.id}:{angle}",
        num_ctx=settings["num_ctx_draft"],
        refresh=refresh,
        client=client,
    )
    if short := short_sections(draft):
        variables["feedback"] = (
            "Your first draft was too short: "
            + "; ".join(f"{name} had {n} words, it needs at least {least}" for name, n, least in short)
            + ". Write the whole entry again at full length, using more of the dossier's points and groups."
        )
        draft, run = llm.chat_json(
            con,
            llm.prompt("draft"),
            variables,
            Draft,
            step="draft",
            entity=f"{question.id}:{angle}",
            num_ctx=settings["num_ctx_draft"],
            refresh=refresh,
            client=client,
        )
    draft = Draft(
        **{
            k: [normalise_markers(n) for n in v] if isinstance(v, list) else normalise_markers(v)
            for k, v in draft.model_dump().items()
        }
    )
    point = next((p for p in config.points() if p.id == point_id), None)
    threads: dict[str, list[str]] = {"deeper": [], "wider": [], "upstream": [], "downstream": []}
    for f in dossier.get("follow_ups", []):
        threads[f["kind"]].append(re.sub(rf"\s*\({f['kind']}\)\s*$", "", f["question"]))
    frontmatter = {
        "title": draft.title,
        "dek": draft.dek,
        "question_id": question.id,
        "season": "s01",
        "system": question.system_id or "",
        "forces": question.forces[:3],
        "point_id": point_id,
        "pin": {"lat": point.pin.lat, "lon": point.pin.lon} if point else None,
        "notice": draft.notice,
        "threads": threads,
        "angle": chosen["title"],
        "draft_run": run.run_id,
    }
    text = render(frontmatter, draft)
    path = entry_path(slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and content_hash(path.read_text()) != _recorded_hash(con, slug):
        path = path.with_name(f"{slug}.regenerated.md")
    path.write_text(text)
    if path.name == f"{slug}.md":
        con.execute(
            "INSERT OR REPLACE INTO entries (slug, question_id, point_id, status, path, content_hash) "
            "VALUES (?, ?, ?, 'draft', ?, ?)",
            [slug, question.id, point_id, str(path.relative_to(db.data_dir())), content_hash(text)],
        )
        con.execute(
            "INSERT INTO entry_events (slug, from_status, to_status, content_hash, reason) "
            "VALUES (?, NULL, 'draft', ?, ?)",
            [slug, content_hash(text), f"draft run {run.run_id}"],
        )
    return path


def _recorded_hash(con: duckdb.DuckDBPyConnection, slug: str) -> str | None:
    row = con.execute("SELECT content_hash FROM entries WHERE slug = ?", [slug]).fetchone()
    return row[0] if row else None
