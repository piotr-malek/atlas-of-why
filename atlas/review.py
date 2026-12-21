import json
from pathlib import Path
from typing import Literal

import duckdb
from pydantic import BaseModel, Field

from atlas import db, lint, llm
from atlas.draft import content_hash
from atlas.workbench import workbench

CHECKLIST = {
    "K1": "every striking fact has its cause",
    "K2": "local names have a plain noun",
    "K3": "technical words explained",
    "K4": "no literally wrong shortcut",
    "K5": "nothing seen or felt without a source",
    "K6": "every factual sentence cited",
    "K7": "disagreements shown",
    "K8": "familiar units and comparisons",
    "K9": "reads as a story, not a list",
}


class Item(BaseModel):
    passed: bool
    failures: list[str]


class Asked(BaseModel):
    question: str
    answered: Literal["yes", "partly", "no"]
    importance: Literal["high", "medium", "low"]


class Checklist(BaseModel):
    K1: Item
    K2: Item
    K3: Item
    K4: Item
    K5: Item
    K6: Item
    K7: Item
    K8: Item
    K9: Item


class Repeat(BaseModel):
    first: str = Field(description="exact words from the first place the fact appears")
    second: str = Field(description="exact words from the later place that tells it again")


class Review(BaseModel):
    checklist: Checklist
    reader_questions: list[Asked]
    repeats: list[Repeat] = Field(default_factory=list)


def review(con: duckdb.DuckDBPyConnection, slug: str, *, refresh: bool = False, client=None) -> tuple[Path, Review]:
    """A first reader's report for the editor: the checklist and the questions the story leaves open."""
    question_id, rel_path = con.execute("SELECT question_id, path FROM entries WHERE slug = ?", [slug]).fetchone()
    text = (db.data_dir() / rel_path).read_text()
    front, body = lint.split_entry(text)
    result, _ = llm.chat_json(
        con,
        llm.prompt("review"),
        {"story": f"# {front.get('title', slug)}\n\n{body}"},
        Review,
        step="review",
        entity=slug,
        refresh=refresh,
        client=client,
    )
    digest = content_hash(text)
    folder = workbench() / "reviews"
    folder.mkdir(parents=True, exist_ok=True)
    passed = sum(getattr(result.checklist, k).passed for k in CHECKLIST)
    asked = result.reader_questions
    lines = [
        f"# First-reader review: {front.get('title', slug)}",
        "",
        f"Entry hash `{digest}`. Checklist {passed} of {len(CHECKLIST)} passed. "
        f"Reader questions: {len(asked)}, answered "
        + ", ".join(f"{a} {sum(q.answered == a for q in asked)}" for a in ("yes", "partly", "no"))
        + ".",
        "",
        "## Checklist",
        "",
    ]
    for key, label in CHECKLIST.items():
        item = getattr(result.checklist, key)
        lines.append(f"- {'✅' if item.passed else '❌'} {key} {label}")
        lines += [f"  - “{f}”" for f in item.failures]
    lines += ["", "## Questions a reader still has", ""]
    order = {"high": 0, "medium": 1, "low": 2}
    for q in sorted(asked, key=lambda q: (q.answered == "yes", order[q.importance])):
        lines.append(f"- {q.importance}, answered {q.answered}: {q.question}")
    if result.repeats:
        lines += ["", "## Told twice", ""]
        lines += [f"- “{r.first}” / “{r.second}”" for r in result.repeats]
    path = folder / f"{slug}-{digest}.md"
    path.write_text("\n".join(lines) + "\n")
    (folder / f"{slug}-{digest}.json").write_text(json.dumps(result.model_dump(), ensure_ascii=False, indent=1))
    return path, result


def latest(slug: str) -> Review | None:
    """The newest saved review of the entry, whatever text it read."""
    found = sorted((workbench() / "reviews").glob(f"{slug}-*.json"), key=lambda p: p.stat().st_mtime)
    return Review.model_validate_json(found[-1].read_text()) if found else None
