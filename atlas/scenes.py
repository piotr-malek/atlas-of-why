import json
from pathlib import Path

import duckdb
from pydantic import BaseModel, Field

from atlas import config, dig, gaps, llm, read, research
from atlas.http import Http
from atlas.workbench import workbench

QUESTIONS = {
    "s1": "Who was there, and what did they see, hear, smell, touch or have to do? (a traveller, a prisoner, an "
    "official, a farmer, a diver, a child)",
    "s2": "What did somebody say, shout, sing, joke, fear or bet?",
    "s3": "What went wrong or surprised people, and what did they do next?",
    "s4": "How does one day, night or season of the work go, step by step, with its tools, gestures and sounds?",
    "s5": "What do people here tell each other about how it began, and what do they still do because of it?",
    "s6": "What did the animals, the water or the weather do in front of a witness?",
}


class SceneLead(BaseModel):
    url: str
    title: str
    why: str
    look_for: list[str] = Field(description="3 to 8 words the passage would contain, as the source spells them")


class SceneLeads(BaseModel):
    leads: list[SceneLead]


class Added(BaseModel):
    """A scene somebody found by hand; its quote is checked on the page like every other."""

    claim: str
    quote: str
    title: str
    url: str
    source_kind: str = "other"


def path_for(question_id: str) -> Path:
    return workbench() / "research" / f"{question_id}.scenes.json"


def saved(question_id: str) -> dict:
    path = path_for(question_id)
    return json.loads(path.read_text()) if path.exists() else {"pages": [], "kept": [], "rejected": []}


def find(
    con: duckdb.DuckDBPyConnection, question: dig.Question, *, refresh: bool = False, client=None
) -> list[read.Page]:
    """Claude with web search only: old books, travellers, archives and reportage; it reads nothing."""
    countries = {c.iso2: c.name for c in config.scope().countries}
    leads, _ = llm.chat_json(
        con,
        llm.prompt("scenes_find"),
        {
            "question": question.text,
            "place": question.place,
            "country": countries.get(question.country, question.country),
            "asks": "\n".join(f"- {q}" for q in QUESTIONS.values()),
        },
        SceneLeads,
        step="scenes_find",
        entity=question.id,
        refresh=refresh,
        client=client or llm.ClaudeCode(),
        tools=["WebSearch"],
        allowed=["WebSearch"],
    )
    return [read.Page(url=lead.url, title=lead.title, look_for=lead.look_for) for lead in leads.leads]


def _store(con: duckdb.DuckDBPyConnection, question_id: str, kept: list[dict], rejected: list[dict], pages) -> dict:
    """Append to the question's scenes: an id that a draft already cites never moves."""
    store = saved(question_id)
    have = {(c["url"], c["quote"]) for c in store["kept"]}
    new = [c for c in kept if (c["url"], c["quote"]) not in have]
    for n, c in enumerate(new, start=max((c["position"] for c in store["kept"]), default=0) + 1):
        c["position"] = n
    store = {
        "pages": store["pages"] + [u for u in pages if u not in store["pages"]],
        "kept": store["kept"] + new,
        "rejected": store["rejected"] + rejected,
    }
    path = path_for(question_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(store, ensure_ascii=False, indent=1))
    research.load(con, question_id, store["kept"], [], prefix="s")
    return {"new": len(new), "rejected": rejected, "scenes": len(store["kept"])}


def collect(
    con: duckdb.DuckDBPyConnection,
    question: dig.Question,
    *,
    http: Http,
    pages: list[read.Page] | None = None,
    refresh: bool = False,
    client=None,
    reader=None,
    progress=None,
) -> dict:
    """Claude finds the pages, the reader (gemma) lifts the scenes out of them, code checks every quote."""
    before = saved(question.id)
    if before["kept"] and not refresh and pages is None:
        gaps.reload(con, question.id)
        return {"new": 0, "rejected": [], "scenes": len(before["kept"])}
    if pages is None:
        pages = find(con, question, refresh=refresh, client=client)
    kept, rejected = read.read(
        con,
        question,
        None,
        pages,
        http=http,
        client=reader,
        progress=progress,
        asks=QUESTIONS,
        topic="scene",
        prompt="scenes_read",
        around=config.settings()["read"]["scene_context_chars"],
    )
    return _store(con, question.id, kept, rejected, [p.url for p in pages])


def add(con: duckdb.DuckDBPyConnection, question_id: str, found: list[Added], http: Http) -> dict:
    rows = [research.Found.model_construct(**f.model_dump(), topic="scene") for f in found]
    kept, rejected = research.check(rows, http, around=config.settings()["read"]["scene_context_chars"])
    return _store(con, question_id, kept, rejected, [f.url for f in found])
