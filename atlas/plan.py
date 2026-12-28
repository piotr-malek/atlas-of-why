import json
import re
from typing import Literal

import duckdb
from pydantic import BaseModel, Field

from atlas import config, dig, llm
from atlas.workbench import workbench


class ReaderQuestion(BaseModel):
    id: str
    q: str
    kind: str = Field(description="place, mechanism or sceptic")


class Section(BaseModel):
    key: Literal["land_and_water", "people", "change"]
    whys: list[str]


class Plan(BaseModel):
    main_why: str
    sections: list[Section]
    questions: list[ReaderQuestion]
    glosses: list[str] = Field(description="local names and technical words a reader needs explained")
    wikipedia_titles: list[str] = Field(default_factory=list, max_length=6)
    search_queries: list[str] = Field(default_factory=list, max_length=4)


def path_for(question_id: str):
    return workbench() / "plans" / f"{question_id}.json"


def make_plan(con: duckdb.DuckDBPyConnection, question: dig.Question, *, refresh: bool = False, client=None) -> Plan:
    countries = {c.iso2: c.name for c in config.scope().countries}
    plan, _ = llm.chat_json(
        con,
        llm.prompt("plan"),
        {
            "question": question.text,
            "place": question.place,
            "country": countries.get(question.country, question.country),
            "hook": question.hook or "(none)",
        },
        Plan,
        step="plan",
        entity=question.id,
        refresh=refresh,
        client=client,
    )
    path = path_for(question.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan.model_dump(), ensure_ascii=False, indent=1))
    return plan


def load(question_id: str) -> Plan | None:
    path = path_for(question_id)
    return Plan.model_validate_json(path.read_text()) if path.exists() else None


def question_ids(plan: Plan) -> dict[str, str]:
    ids = {q.id: q.q for q in plan.questions}
    for section in plan.sections:
        for why in section.whys:
            if m := re.match(r"\s*(q\d+)\s*:\s*(.+)", why):
                ids[m.group(1)] = f"[{section.key}] {m.group(2)}"
    return ids


def section_of(plan: Plan) -> dict[str, str]:
    return {
        m.group(1): section.key
        for section in plan.sections
        for why in section.whys
        if (m := re.match(r"\s*(q\d+)\s*:", why))
    }


def text(plan: Plan) -> str:
    lines = [f"Main: {plan.main_why}"]
    lines.append("Whys to cover (a research checklist: neither the story's sections nor their order):")
    for section in plan.sections:
        lines += [f"  - {why}" for why in section.whys]
    lines.append("Reader questions:")
    lines += [f"  - {q.id} ({q.kind}): {q.q}" for q in plan.questions]
    return "\n".join(lines)
