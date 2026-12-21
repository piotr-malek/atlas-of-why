import json
from typing import Literal

import duckdb
import yaml
from pydantic import BaseModel, Field

from atlas import entries, lint, llm, verify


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


def repair(con: duckdb.DuckDBPyConnection, slug: str, results: list[dict], *, client=None) -> int:
    """Rewrite or drop the sentences verify found unsupported or partly supported, keeping the writer's voice."""
    entry = entries.get(con, slug)
    written = verify.overrides(slug)
    bad = [r for r in results if r["verdict"] in ("unsupported", "partly") and r["key"] not in written]
    if not bad:
        return 0
    text = entry.path.read_text()
    refs = list(dict.fromkeys(ref for r in bad for ref in lint.markers(r["sentence"])))
    claims = con.execute(
        "SELECT id, summary FROM claim_groups WHERE question_id = ? ORDER BY position", [entry.question_id]
    ).fetchall()
    fixes, _ = llm.chat_json(
        con,
        llm.prompt("repair"),
        {
            "title": slug,
            "text": text,
            "flagged": "\n".join(
                f"- {r['key']} | {r['verdict']} | {r['problem']} | {r['fix']} | {r['sentence']}" for r in bad
            ),
            "evidence": verify.evidence_for(con, entry.question_id, refs),
            "claims": "\n".join(f"{gid.removeprefix(entry.question_id + ':')} {summary}" for gid, summary in claims),
        },
        Fixes,
        step="repair",
        entity=slug,
        client=client,
    )
    new_text, done = apply(text, {r["key"]: r["sentence"] for r in bad}, fixes.fixes)
    if done:
        entry.path.write_text(new_text)
    return done


def verify_and_repair(con: duckdb.DuckDBPyConnection, slug: str, reuse: list[dict] | None = None):
    """Verify, then up to two rounds of repair, each re-checking only the sentences it changed."""
    report = verify.verify(con, slug, reuse=reuse)
    fixed = 0
    for _ in range(2):
        results = json.loads(report.with_suffix(".json").read_text())
        if not (done := repair(con, slug, results)):
            break
        fixed += done
        report = verify.verify(con, slug, reuse=results)
    return report, fixed
