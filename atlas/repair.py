import dataclasses
from typing import Literal

import duckdb
import yaml
from pydantic import BaseModel, Field

from atlas import draft, entries, lint, llm, read, research, verify


class Fix(BaseModel):
    key: str
    action: Literal["rewrite", "delete"]
    text: str | None = Field(default=None, description="the new sentence, with its marker, when action is rewrite")


class Fixes(BaseModel):
    fixes: list[Fix]


def apply_visit(text: str, old: str, new: str) -> str | None:
    """Replace a sentence of the front matter's visitor block; None if the block does not hold it."""
    if not text.startswith("---\n"):
        return None
    _, front_text, body = text.split("---\n", 2)
    front = yaml.safe_load(front_text) or {}
    visit = front.get("visit") or {}
    key = next((k for k, v in visit.items() if isinstance(v, str) and old in " ".join(v.split())), None)
    if key is None:
        return None
    value = " ".join(visit[key].split())
    visit[key] = " ".join(value.replace(old, new, 1).split())
    if not visit[key]:
        del visit[key]
    front["visit"] = visit
    return "---\n" + yaml.safe_dump(front, sort_keys=False, allow_unicode=True, width=1000) + "---\n" + body


def apply(text: str, sentences: dict[str, str], fixes: list[Fix]) -> tuple[str, int]:
    """Replace each flagged sentence in the body once; in the front matter only the visitor block is touched."""
    done = 0
    for fix in fixes:
        old = sentences.get(fix.key)
        new = (fix.text or "").strip() if fix.action == "rewrite" else ""
        if old and new != old and (changed := apply_visit(text, old, new)) is not None:
            text = changed
            done += 1
    head, sep, body = text.partition("\n---\n")
    if not sep:
        head, body = "", text
    for fix in fixes:
        old = sentences.get(fix.key)
        if not old or old not in body:
            continue
        new = (fix.text or "").strip() if fix.action == "rewrite" else ""
        cut = old.rfind("**") + 2
        if cut > 1 and "**" not in new:
            old = old[cut:].strip()
        if not old or new == old:
            continue
        if new and new in body:
            new = ""
        if new:
            body = body.replace(old, new, 1)
        else:
            body = next(body.replace(form, "", 1) for form in (" " + old, old + " ", old) if form in body)
        done += 1
    return (head + sep + body) if sep else body, done


def repair(con: duckdb.DuckDBPyConnection, slug: str, gaps: list, new_refs: list[str] = (), *, client=None) -> int:
    """Opus fixes the listed sentences: the checker's flags and the final read's gaps, in one call.

    The claim list goes in the system prompt, which Claude Code caches, so a story's later rounds read it cheaply."""
    entry = entries.get(con, slug)
    text = entry.path.read_text()
    rows = {key: (where, s) for where, s, key in verify.keyed(text)}
    keys = list(dict.fromkeys(k for g in gaps for k in g.keys if k in rows))
    if not keys:
        return 0
    hosts = research.claim_hosts(con, entry.question_id)
    refs = list(dict.fromkeys([r for k in keys for r in lint.markers(rows[k][1])] + list(new_refs)))
    claims = con.execute(
        "SELECT id, summary FROM claim_groups WHERE question_id = ? ORDER BY id", [entry.question_id]
    ).fetchall()
    allowed = "\n".join(
        f"{ref} {summary}"
        for gid, summary in claims
        if not read.blocked(f"https://{hosts.get(ref := gid.removeprefix(entry.question_id + ':'), '')}/")
    )
    base = llm.prompt("repair")
    system = base.system + "\n\nAll claim ids you may cite (id claim):\n" + allowed
    fixes, _ = llm.chat_json(
        con,
        dataclasses.replace(base, system=system),
        {
            "title": slug,
            "text": text,
            "gaps": "\n".join(f"- {g.id} | {g.kind} | {g.where}: {g.problem}" for g in gaps),
            "sentences": "\n".join(f"- {k} | {rows[k][0]} | {rows[k][1]}" for k in keys),
            "evidence": verify.evidence_for(con, entry.question_id, refs),
        },
        Fixes,
        step="repair",
        entity=slug,
        client=client,
    )
    chosen = [
        f.model_copy(update={"text": draft.normalise_markers(f.text)}) if f.text else f
        for f in fixes.fixes
        if f.key in rows
    ]
    new_text, done = apply(text, {k: rows[k][1] for k in keys}, chosen)
    if done:
        entry.path.write_text(new_text)
    return done
