import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import duckdb

from atlas import config, dig, draft, entries, lint, read, repair, research, review, verify, visit
from atlas.http import Http
from atlas.workbench import workbench

NOTE_LINK = re.compile(r"\]\(note:[^)]+\)")
WORDS = re.compile(r"^(\d+) words \(want (\d+)–(\d+)\)")
VISIT_ASKS = {"see": "v1", "getting_there": "v3", "best_time": "v4"}


@dataclass
class Gap:
    id: str
    kind: str
    where: str
    problem: str
    keys: list[str]
    ask: str | None = None
    found: int = 0
    pages: list[str] = field(default_factory=list)


def research_path(question_id: str) -> Path:
    return workbench() / "research" / f"{question_id}.gaps.json"


def plain(sentence: str) -> str:
    return " ".join(NOTE_LINK.sub("", lint.MARKER.sub("", sentence)).replace("[", "").replace("**", "").split())


def visit_hosts(con: duckdb.DuckDBPyConnection, question_id: str, hosts: dict[str, str], field_name: str) -> set[str]:
    """Sites behind the claims that answer a visitor field: its visitor question, or this gap in a later round."""
    rows = con.execute(
        "SELECT id, answers FROM claim_groups WHERE question_id = ? AND (id LIKE ? OR id LIKE ?)",
        [question_id, f"{question_id}:v%", f"{question_id}:g%"],
    ).fetchall()
    wanted = {VISIT_ASKS[field_name], f"visit:{field_name}"}
    out = set()
    for gid, answers in rows:
        ref = gid.removeprefix(f"{question_id}:")
        if wanted & set(answers or []) and not read.blocked(f"https://{hosts.get(ref, '')}/"):
            out.add(hosts.get(ref, ""))
    return out - {""}


def find(con: duckdb.DuckDBPyConnection, slug: str, results: list[dict] | None = None) -> list[Gap]:
    """What is still weak: open verify items, note-only or blocked-site sentences, thin visitor lines,
    sections over their limit, facts told twice."""
    entry = entries.get(con, slug)
    text = entry.path.read_text()
    front, _ = lint.split_entry(text)
    note = slug.startswith("note-")
    place = front.get("title", slug) if note else dig.load(con, entry.question_id).place
    rows = verify.keyed(text)
    by_key = {key: (where, s) for where, s, key in rows}
    hosts = research.claim_hosts(con, entry.question_id)
    written = verify.overrides(slug)
    gaps: dict[str, Gap] = {}

    def ask(sentence: str) -> str:
        return f"What does the evidence say about {place} on this: {plain(sentence)}"

    for r in verify.latest_results(con, slug) if results is None else results:
        if r["key"] in by_key and r["verdict"] in ("partly", "unsupported") and r["key"] not in written:
            problem = f"{r['verdict']}: {r['problem'] or 'not backed by its claims'}"
            problem += f" Checker's suggestion: {r['fix']}" if r.get("fix") else ""
            gaps[r["key"]] = Gap(r["key"], "evidence", r["section"], problem, [r["key"]], ask(r["sentence"]))
    for where, sentence, key in rows:
        if key in gaps:
            continue
        refs = lint.markers(sentence)
        if NOTE_LINK.search(sentence) and not refs:
            problem = "rests only on the general rule in its science note; nothing shows it for this place"
            gaps[key] = Gap(key, "evidence", where, problem, [key], ask(sentence))
        elif key not in written and (
            bad := sorted({hosts[r] for r in refs if r in hosts and read.blocked(f"https://{hosts[r]}/")})
        ):
            problem = f"cites {', '.join(bad)}, a site that may not be relied on"
            gaps[key] = Gap(key, "source", where, problem, [key], ask(sentence))

    rules = config.settings()["entry"]["visit_words"]
    need = config.settings()["gaps"]["visit_min_hosts"]
    block = front.get("visit") or {}
    for name, ask_id in {} if note else VISIT_ASKS.items():
        label = lint.VISIT_FIELDS[name]
        keys = [key for where, _, key in rows if where == f"Visit: {label}"]
        found = visit_hosts(con, entry.question_id, hosts, name)
        thin = name == "see" and len(found) < need
        if not keys or thin or lint.words(str(block.get(name, ""))) < rules[name][0]:
            where = f"Visit: {label}"
            problem = f"{len(found)} sites behind it (want {need}); " if thin else ""
            problem += "the line is missing" if not keys else "make it concrete: name what a visitor sees"
            gaps[f"visit:{name}"] = Gap(f"visit:{name}", "visit", where, problem, keys, visit_question(ask_id))

    story = lint.story_sections(lint.split_entry(text)[1])
    for p in lint.lint(text, [], set()):
        m = WORDS.match(p.message)
        if not m or int(m.group(1)) <= int(m.group(3)):
            continue
        if p.where in story or p.where.startswith("Visit: "):
            keys = [key for where, _, key in rows if where == p.where and not by_key[key][1].startswith("**")]
            gaps[f"length:{p.where}"] = Gap(f"length:{p.where}", "length", p.where, p.message, keys)

    if (latest := review.latest(slug)) is not None:
        order = {key: n for n, (*_, key) in enumerate(rows)}
        for told in latest.repeats:
            pair = [k for k in (locate(rows, q) for q in (told.first, told.second)) if k]
            if len(set(pair)) < 2 or any(by_key[k][0] not in story for k in pair):
                continue
            first, second = sorted(pair, key=order.get)
            problem = f"tells again what “{plain(by_key[first][1])[:80]}” already told"
            gaps[f"repeat:{second}"] = Gap(f"repeat:{second}", "repeat", by_key[second][0], problem, [second])
        if not note and not latest.checklist.K9.passed:
            for flow in list_like(text, latest.checklist.K9.failures):
                gaps[flow.id] = flow
    return list(gaps.values())


def list_like(text: str, failures: list[str]) -> list[Gap]:
    """Paragraphs of the story that the first reader quoted as reading like a list of facts."""
    _, body = lint.split_entry(text)
    story = lint.story_sections(body)
    found: dict[str, Gap] = {}
    for name, part in lint.sections(body):
        if name not in story:
            continue
        for para in part.split("\n\n"):
            sentences = lint.sentences(para)
            flat = plain(" ".join(sentences))
            hits = [f for f in failures if len(plain(f)) > 15 and _quoted(plain(f), flat)]
            if sentences and hits:
                keys = [verify.sentence_key(s) for s in sentences]
                problem = (
                    "the first reader says this paragraph reads like a list of facts, not a line of thought "
                    f"(quoted: “{hits[0][:120]}”)"
                )
                found[f"flow:{keys[0]}"] = Gap(f"flow:{keys[0]}", "flow", name, problem, keys)
    return list(found.values())


def _quoted(quote: str, para: str) -> bool:
    return any(part.strip() and part.strip() in para for part in re.split(r"\.\.\.|…", quote))


def visit_question(ask_id: str) -> str:
    return visit.QUESTIONS[ask_id] + " Name each place or detail."


def locate(rows: list[tuple[str, str, str]], quote: str) -> str | None:
    want = plain(quote).rstrip(".").lower()
    return next((key for _, s, key in rows if want and want in plain(s).lower()), None)


def saved(question_id: str) -> dict:
    path = research_path(question_id)
    return json.loads(path.read_text()) if path.exists() else {"pages": [], "kept": [], "rejected": []}


def reload(con: duckdb.DuckDBPyConnection, question_id: str) -> None:
    """Load the gap claims (g001…) and the scenes (s001…) again: reloading the story's claims drops them."""
    from atlas import scenes

    if kept := saved(question_id)["kept"]:
        research.load(con, question_id, kept, [], prefix="g")
    if kept := scenes.saved(question_id)["kept"]:
        research.load(con, question_id, kept, [], prefix="s")


def research_gaps(
    con: duckdb.DuckDBPyConnection,
    slug: str,
    gaps: list[Gap],
    *,
    http: Http,
    urls: list[str] = (),
    client=None,
    reader=None,
    progress=None,
) -> list[str]:
    """Sonnet finds pages for the gaps that need evidence, gemma reads them; returns the new claim ids."""
    asks = {g.id: g.ask for g in gaps if g.ask}
    if not asks:
        return []
    entry = entries.get(con, slug)
    question = dig.load(con, entry.question_id)
    store = saved(question.id)
    before = set(store["pages"])
    for name in (f"{question.id}.json", f"{question.id}.visit.json"):
        path = workbench() / "research" / name
        before |= set(json.loads(path.read_text())["pages"]) if path.exists() else set()
    problems = {g.id: f"{g.ask} ({g.problem})" for g in gaps if g.ask}
    kept, rejected, pages = read.more(
        con,
        question,
        problems,
        before,
        entity=slug,
        title=lint.split_entry(entry.path.read_text())[0].get("title", slug),
        http=http,
        urls=list(urls),
        topic="gap",
        client=client,
        reader=reader,
        progress=progress,
    )
    start = len(store["kept"])
    for n, c in enumerate(kept, start=start + 1):
        c["position"] = n
    store = {
        "pages": store["pages"] + [u for u in pages if u not in store["pages"]],
        "kept": store["kept"] + kept,
        "rejected": store["rejected"] + rejected,
    }
    research.load(con, question.id, store["kept"], [], prefix="g")
    path = research_path(question.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(store, ensure_ascii=False, indent=1))
    for g in gaps:
        mine = [c for c in kept if g.id in c["answers"]]
        g.found, g.pages = len(mine), sorted({c["url"] for c in mine})
    return [f"g{c['position']:03d}" for c in kept]


def report(slug: str, text: str, found: list[Gap], left: list[Gap], revised: int, pages: list[str]) -> Path:
    folder = workbench() / "gaps"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{slug}-{draft.content_hash(text)}.md"
    lines = [
        f"# Gaps: {slug}",
        "",
        f"Found {len(found)}, read {len(pages)} new pages, revised {revised} sentences. Still open: {len(left)}.",
        "",
        "## Still open (for the editor)",
        "",
        *([f"- {g.kind}, {g.where}: {g.problem}" for g in left] or ["- none"]),
        "",
        "## Fixed or tried during the run",
        "",
    ]
    for g in found:
        lines.append(f"- {g.kind}, {g.where}: {g.problem}" + (f" ({g.found} new claims)" if g.pages else ""))
        lines += [f"  - {u}" for u in g.pages]
    path.write_text("\n".join(lines) + "\n")
    path.with_suffix(".json").write_text(
        json.dumps({"found": [asdict(g) for g in found], "left": [asdict(g) for g in left]}, ensure_ascii=False)
    )
    return path


def close(
    con: duckdb.DuckDBPyConnection,
    slug: str,
    *,
    http: Http | None,
    urls: list[str] = (),
    reuse: list[dict] | None = None,
    client=None,
    reader=None,
    reviser=None,
    checker=None,
    reviewer=None,
    progress=None,
) -> tuple[Path, int, Path, list[Gap]]:
    """Verify; repair round 1 on the checker's flags and the free checks; search and read only for what round 1
    could not back, then round 2; review once; report what is left for the editor."""
    entry = entries.get(con, slug)
    reload(con, entry.question_id)
    written = verify.overrides(slug)
    checked = verify.verify(con, slug, reuse=reuse, client=checker)
    fixed, tried, new_refs = 0, {}, []
    if urls and http is not None:
        wanting = [g for g in find(con, slug) if g.ask]
        new_refs = research_gaps(con, slug, wanting, http=http, urls=list(urls), client=client, reader=reader)
        tried |= {g.id: g for g in wanting}
    for round_ in (1, 2):
        results = json.loads(checked.with_suffix(".json").read_text())
        todo = [
            g
            for g in find(con, slug, results)
            if g.kind != "repeat" and not (g.kind == "evidence" and set(g.keys) <= set(written))
        ]
        if not todo:
            break
        wanting = [g for g in todo if g.ask]
        if round_ == 2 and http is not None and wanting:
            new_refs += research_gaps(con, slug, wanting, http=http, client=client, reader=reader, progress=progress)
        tried |= {g.id: g for g in todo}
        if not (done := repair.repair(con, slug, todo, new_refs, client=reviser)):
            break
        fixed += done
        checked = verify.verify(con, slug, reuse=results, client=checker)
    if not slug.startswith("note-"):
        review.review(con, slug, client=reviewer)
        flow = [g for g in find(con, slug) if g.kind == "flow"]
        if flow and (done := repair.repair(con, slug, flow, client=reviser)):
            fixed += done
            tried |= {g.id: g for g in flow}
            results = json.loads(checked.with_suffix(".json").read_text())
            checked = verify.verify(con, slug, reuse=results, client=checker)
    left = find(con, slug)
    pages = sorted({u for g in tried.values() for u in g.pages})
    path = report(slug, entry.path.read_text(), list(tried.values()), left, fixed, pages)
    return checked, fixed, path, left
