"""Settle what the checkers dispute, so that the review page asks Piotr only for real decisions."""

import json
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from typing import Literal

import duckdb
import yaml
from pydantic import BaseModel
from rapidfuzz import fuzz

from atlas import db, draft, entries, lint, llm, repair, verify
from atlas.http import Http
from atlas.webtext import fetch
from atlas.workbench import workbench

OWN = "No source says this:"
ROUNDS = 4
BATCH = 12
QUOTE = re.compile(r'["“]([^"“”]{4,})["”]')
COMMON = set(
    [
        "The",
        "This",
        "That",
        "These",
        "Those",
        "When",
        "Where",
        "What",
        "Then",
        "After",
        "Before",
        "Today",
        "They",
        "Their",
        "There",
        "Each",
        "Most",
        "Many",
        "Some",
        "With",
        "From",
        "Here",
        "Once",
        "Every",
        "Because",
        "While",
        "Until",
        "Since",
        "Even",
        "Only",
        "Another",
        "Others",
    ]
)


class ContextVerdict(BaseModel):
    key: str
    verdict: Literal["ok", "wording", "fact"]
    problem: str | None = None


class ContextVerdicts(BaseModel):
    sentences: list[ContextVerdict]


class Ruling(BaseModel):
    key: str
    action: Literal["keep", "own", "rewrite", "delete", "ask"]
    ask: Literal["contradiction", "evidence", "hook", "sensitive"] | None = None
    reason: str | None = None
    text: str | None = None


class Translation(BaseModel):
    passage: str
    english: str


class Rulings(BaseModel):
    rulings: list[Ruling]
    translations: list[Translation] = []


class Audit(BaseModel):
    key: str
    holds: bool
    why: str | None = None


class Audits(BaseModel):
    audits: list[Audit]


@cache
def saved_page(url: str) -> str:
    """The page as it was saved during research; never a new download."""
    http = Http(cache_dir=db.data_dir() / "cache" / "http")
    if not http._cache_file("GET", url, None, None).exists():
        return ""
    try:
        got = fetch(http, url)
    except Exception:
        return ""
    return " ".join(got.text.split()) if got else ""


def around(page: str, quote: str, sentences: str) -> str:
    """The page's start, the text around the quote, and up to three places naming what the sentences name."""
    if not page:
        return ""
    at = page.find(quote[:60])
    if at < 0:
        hit = fuzz.partial_ratio_alignment(quote[:200], page[:400000])
        at = hit.dest_start if hit and hit.score > 85 else -1
    out = [page[:250]]
    if at >= 0:
        out.append(page[max(0, at - 600) : at + len(quote) + 600])
    names = [w for w in dict.fromkeys(re.findall(r"[A-Z][a-z]{3,}|[12][0-9]{3}", sentences)) if w not in COMMON]
    for name in names:
        if len(out) >= 5:
            break
        if not any(name in o for o in out) and (i := page.find(name)) >= 0:
            out.append(page[max(0, i - 200) : i + 250])
    return " […] ".join(out)


def passages(con: duckdb.DuckDBPyConnection, question_id: str, sentences: list[str]) -> dict[str, dict]:
    """Every stored passage the sentences cite, with more of its page, by passage id (r012, r012#1, …)."""
    refs = list(dict.fromkeys(ref for s in sentences for ref in lint.markers(s)))
    out: dict[str, dict] = {}
    for q in verify.quotes_for(con, question_id, refs):
        if not q["quote"]:
            continue
        n = sum(k.split("#")[0] == q["ref"] for k in out)
        said = " ".join(s for s in sentences if q["ref"] in lint.markers(s))
        page = saved_page(q["url"]) if q.get("url") else ""
        out[f"{q['ref']}#{n}" if n else q["ref"]] = q | {"more": around(page, q["quote"], said)}
    return out


def shown(found: dict[str, dict]) -> str:
    lines = []
    for key, q in found.items():
        lines.append(f"[{key}] {q['title']}{' FOREIGN' if q.get('summary') else ''}: “{q['quote']}”")
        if q.get("translation"):
            lines.append(f"    English: “{q['translation']}”")
        if q.get("summary"):
            lines.append(f"    What the reader noted in English: {q['summary']}")
        if q["more"]:
            lines.append(f"    More of the same page: {q['more']}")
    return "\n".join(lines) or "(none)"


def settled(slug: str) -> dict[str, dict]:
    """What the settling step decided, by sentence key: kept, own, changed or ask."""
    path = workbench() / "settled" / f"{slug}.yaml"
    return (yaml.safe_load(path.read_text()) or {}) if path.exists() else {}


def _save(slug: str, name: str, content: dict) -> None:
    path = workbench() / name / f"{slug}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(content, sort_keys=False, allow_unicode=True, width=10**6))


def context_check(con: duckdb.DuckDBPyConnection, slug: str, *, client=None, refresh: bool = False) -> int:
    """The second checker: sees more of each page than the first. Checks new sentences only; returns how many."""
    entry = entries.get(con, slug)
    text = entry.path.read_text()
    title = lint.split_entry(text)[0].get("title", slug)
    rows = verify.keyed(text)
    known = {} if refresh else verify.context_verdicts(slug)
    todo: dict[str, list[tuple[str, str]]] = {}
    for where, sentence, key in rows:
        if key not in known:
            todo.setdefault("Visit" if where.startswith("Visit") else where, []).append((key, sentence))
    batches = [part[i : i + BATCH] for part in todo.values() for i in range(0, len(part), BATCH)]

    def check(batch: list[tuple[str, str]]) -> dict[str, dict]:
        cursor = con.cursor()
        found = passages(cursor, entry.question_id, [s for _, s in batch])
        result, _ = llm.chat_json(
            cursor,
            llm.prompt("context_check"),
            {
                "title": title,
                "evidence": shown(found),
                "sentences": "\n".join(f"- {k} | {', '.join(lint.markers(s)) or 'none'} | {s}" for k, s in batch),
            },
            ContextVerdicts,
            step="context_check",
            entity=slug,
            client=client,
            refresh=refresh,
        )
        keys = {k for k, _ in batch}
        got = {v.key: {"verdict": v.verdict, "problem": v.problem} for v in result.sentences if v.key in keys}
        missing = {"verdict": "fact", "problem": "the second checker returned no verdict for this sentence"}
        return {k: got.get(k, missing) for k in keys}

    with ThreadPoolExecutor(6) as pool:
        for verdicts in pool.map(check, batches):
            known |= verdicts
    live = {key for *_, key in rows}
    path = verify.context_path(slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({k: v for k, v in known.items() if k in live}, ensure_ascii=False, indent=1))
    return sum(map(len, batches))


def check(con: duckdb.DuckDBPyConnection, slug: str, *, client=None, refresh: bool = False) -> list[dict]:
    """Both checkers on the current text; the report flags what either of them disputes."""
    context_check(con, slug, client=client, refresh=refresh)
    path = verify.verify(con, slug, client=client, refresh=refresh)
    return json.loads(path.with_suffix(".json").read_text())


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[\W_]+", " ", unicodedata.normalize("NFKC", text).lower()).split())


def _inside(quote: str, texts: list[str]) -> bool:
    parts = [_norm(p) for p in re.split(r"\.\.\.|…|\[[^\]]*\]", quote)]
    return all(any(p in t or (len(p) > 14 and fuzz.partial_ratio(p, t) >= 95) for t in texts) for p in parts if p)


def proven(reason: str) -> bool:
    """Older overrides hold stock reasons without a quote; those are disputes again."""
    return bool(QUOTE.search(reason)) or reason.startswith(OWN) or "Piotr" in reason


def bad_reason(reason: str, sources: list[str], other: list[str]) -> str | None:
    """Why a reason can't stand: it quotes words no passage holds, or quotes none."""
    quotes = QUOTE.findall(reason)
    src, rest = [_norm(t) for t in sources], [_norm(t) for t in other]
    if bad := [q for q in quotes if not _inside(q, src + rest)]:
        return f"these quotes are not in any passage: {bad}"
    if not reason.startswith(OWN) and not any(len(q) >= 8 and _inside(q, src) for q in quotes):
        return "the reason quotes no source passage"
    return None


def bad_rewrite(old: str, new: str, known: set[str]) -> str | None:
    cited = set(lint.markers(new))
    if cited - known or (lint.markers(old) and not cited):
        return f"the rewrite cites unknown ids or none: {sorted(cited - known)}"
    grown = lint.words(new) - lint.words(old)
    if grown > max(6, lint.words(old) // 3):
        return f"the rewrite is {grown} words longer: change less"
    return None


def nearby(results: list[dict], row: dict) -> list[dict]:
    """The sentence and its neighbours in the same section."""
    i = next(n for n, r in enumerate(results) if r["key"] == row["key"])
    return [r for r in results[max(0, i - 2) : i + 3] if r["section"] == row["section"]]


def rule(
    con: duckdb.DuckDBPyConnection,
    question_id: str,
    title: str,
    text: str,
    results: list[dict],
    todo: list[dict],
    failed: dict[str, str] | None = None,
    *,
    client=None,
) -> tuple[dict[str, Ruling], dict[str, str]]:
    """Opus rules on each dispute; a second reader audits every defence. Returns sound rulings and rejected ones."""
    near = {r["key"]: nearby(results, r) for r in todo}
    cited = [x["sentence"] for r in todo for x in (near[r["key"]] if not lint.markers(r["sentence"]) else [r])]
    found = passages(con, question_id, list(dict.fromkeys(cited)))
    items = "\n".join(
        f"- {r['key']} | {r['section']} | {r['sentence']}\n    problem: {r['problem']}\n    suggestion: {r.get('fix')}"
        + (f"\n    your last answer was rejected: {failed[r['key']]}" if failed and r["key"] in failed else "")
        for r in todo
    )
    out, _ = llm.chat_json(
        con,
        llm.prompt("settle"),
        {"title": title, "text": text, "items": items, "evidence": shown(found)},
        Rulings,
        step="settle",
        entity=title,
        client=client,
    )
    english = {t.passage.strip("[]"): t.english.strip() for t in out.translations}
    for key, translation in english.items():
        if translation and key in found and found[key].get("summary"):
            con.execute(
                "UPDATE claims SET quote_en = ? WHERE group_id = ? AND quote_en IS NULL "
                "AND trim(regexp_replace(source_span, '\\s+', ' ', 'g')) = ?",
                [translation, f"{question_id}:{found[key]['ref']}", found[key]["quote"]],
            )
    sources = [q.get(k) or "" for q in found.values() for k in ("quote", "translation", "more", "title")]
    sources = [s for s in sources + [english[k] for k in english if k in found] if s]
    known = {q["ref"] for q in found.values()} | set(lint.markers(" ".join(cited)))
    rows, sound, rejected = {r["key"]: r for r in todo}, {}, {}
    for g in out.rulings:
        r = rows.get(g.key)
        if not r:
            continue
        g.reason = " ".join((g.reason or "").split())
        g.text = draft.normalise_markers(g.text.strip()) if g.text else None
        if g.action == "own" and not g.reason.startswith(OWN):
            g.reason = f"{OWN} {g.reason}"
        why = None
        if g.action in ("keep", "own"):
            why = bad_reason(g.reason, sources, [r["sentence"], r["problem"] or "", r.get("fix") or ""])
        elif g.action == "rewrite":
            why = bad_rewrite(r["sentence"], g.text, known) if g.text else "a rewrite needs the new sentence in text"
        elif g.action == "ask" and not (g.ask and g.reason):
            why = "an ask needs its kind and the choice in plain words"
        if why:
            rejected[g.key] = why
        else:
            sound[g.key] = g
    if kept := [g for g in sound.values() if g.action in ("keep", "own")]:
        defended = "\n".join(
            f"- {g.key} | {rows[g.key]['sentence']}\n    around it: {' '.join(x['sentence'] for x in near[g.key])}\n"
            f"    objection: {rows[g.key]['problem']}\n    defence: {g.reason}"
            for g in kept
        )
        audits, _ = llm.chat_json(
            con,
            llm.prompt("settle_audit"),
            {"title": title, "evidence": shown(found), "items": defended},
            Audits,
            step="settle_audit",
            entity=title,
            client=client,
        )
        passed = {a.key for a in audits.audits if a.holds}
        whys = {a.key: a.why for a in audits.audits}
        for g in kept:
            if g.key not in passed:
                del sound[g.key]
                rejected[g.key] = f"an auditor says the defence doesn't hold: {whys.get(g.key) or 'no verdict'}"
    return sound, rejected | {k: "no answer" for k in rows if k not in sound and k not in rejected}


def settle(con: duckdb.DuckDBPyConnection, slug: str, *, client=None, refresh: bool = False) -> dict[str, int]:
    """Check with both checkers, settle each dispute, recheck what changed; leave Piotr only what needs him."""
    entry = entries.get(con, slug)
    if unquoted := {k: v for k, v in verify.overrides(slug).items() if not proven(v)}:
        _save(slug, "overrides", {k: v for k, v in verify.overrides(slug).items() if k not in unquoted})
    results = check(con, slug, client=client, refresh=refresh)
    log, failed, changed = settled(slug), {}, 0
    for _ in range(ROUNDS):
        written = verify.overrides(slug)
        asked = {k for k, v in log.items() if v["action"] == "ask"}
        todo = [r for r in results if r["verdict"] in verify.FLAGGED and r["key"] not in written.keys() | asked]
        if not todo:
            break
        text = entry.path.read_text()
        title = lint.split_entry(text)[0].get("title", slug)
        sound, failed = rule(con, entry.question_id, title, text, results, todo, failed, client=client)
        rows, fixes, reasons = {r["key"]: r for r in todo}, [], {}
        for key, g in sound.items():
            row = rows[key]
            note = {"action": g.action, "sentence": row["sentence"], "problem": row["problem"], "reason": g.reason}
            if g.action in ("keep", "own"):
                reasons[key] = g.reason
                log[key] = note
            elif g.action == "ask":
                log[key] = note | {"ask": g.ask, "text": g.text}
            else:
                fixes.append(repair.Fix(key=key, action=g.action, text=g.text))
                log[key] = note | {"text": g.text if g.action == "rewrite" else None}
        if reasons:
            _save(slug, "overrides", written | reasons)
        done = 0
        if fixes:
            new_text, done = repair.apply(text, {k: r["sentence"] for k, r in rows.items()}, fixes)
            if done:
                entry.path.write_text(new_text)
                results = check(con, slug, client=client)
        _save(slug, "settled", log)
        changed += done
        if not done and not failed:
            break
    live = {r["key"] for r in results}
    _save(slug, "overrides", {k: v for k, v in verify.overrides(slug).items() if k in live})
    log = {k: v for k, v in log.items() if k in live or v["action"] in ("rewrite", "delete")}
    for r in results:
        if r["verdict"] in verify.FLAGGED and r["key"] not in verify.overrides(slug) and r["key"] not in log:
            log[r["key"]] = {
                "action": "ask",
                "ask": "evidence",
                "sentence": r["sentence"],
                "problem": r["problem"],
                "reason": f"Not settled after {ROUNDS} rounds. {failed.get(r['key'], '')}".strip(),
                "text": r["fix"],
            }
    _save(slug, "settled", log)
    verify.verify(con, slug, client=client)
    entries.refresh(con, slug)
    asks = [k for k, v in log.items() if v["action"] == "ask" and k in live]
    return {"sentences": len(results), "changed": changed, "kept": len(verify.overrides(slug)), "to_decide": len(asks)}
