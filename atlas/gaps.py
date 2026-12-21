import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import duckdb

from atlas import config, dig, draft, entries, lint, llm, read, repair, research, review, verify, visit
from atlas.http import Http
from atlas.workbench import workbench

NOTE_LINK = re.compile(r"\]\(note:[^)]+\)")
WORDS = re.compile(r"^(\d+) words \(want (\d+)–(\d+)\)")
VISIT_ASKS = {"see": "v1", "getting_there": "v3", "best_time": "v4"}
SECTION_LIMITS = ("Opening", "Land and water", "People", "Change")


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


def keyed(text: str) -> list[tuple[str, str, str]]:
    """(where, sentence, key) for every sentence verify checks, in order."""
    front, body = lint.split_entry(text)
    pairs = [(name, s) for name, part in lint.sections(body) for s in lint.sentences(part)]
    return [(where, s, verify.sentence_key(s)) for where, s in pairs + lint.visit_sentences(front)]


def claim_hosts(con: duckdb.DuckDBPyConnection, question_id: str) -> dict[str, str]:
    rows = con.execute(
        """
        SELECT g.id, s.url
        FROM claim_groups AS g
        JOIN claims AS cl ON cl.group_id = g.id
        JOIN chunks AS ch ON ch.id = cl.chunk_id
        JOIN sources AS s ON s.id = ch.source_id
        WHERE g.question_id = ?
        """,
        [question_id],
    ).fetchall()
    return {gid.removeprefix(f"{question_id}:"): read.host(url) for gid, url in rows}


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


def find(con: duckdb.DuckDBPyConnection, slug: str) -> list[Gap]:
    """What a final read finds still weak: open verify items, note-only or blocked-site sentences,
    thin visitor lines, sections over their limit, facts told twice."""
    entry = entries.get(con, slug)
    question = dig.load(con, entry.question_id)
    text = entry.path.read_text()
    front, body = lint.split_entry(text)
    rows = keyed(text)
    by_key = {key: (where, s) for where, s, key in rows}
    hosts = claim_hosts(con, entry.question_id)
    written = verify.overrides(slug)
    gaps: dict[str, Gap] = {}

    def ask(sentence: str) -> str:
        return f"What does the evidence say about {question.place} on this: {plain(sentence)}"

    for r in verify.latest_results(con, slug):
        if r["key"] in by_key and r["verdict"] in ("partly", "unsupported") and r["key"] not in written:
            problem = r["problem"] or "not backed by its claims"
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
    for name, ask_id in VISIT_ASKS.items():
        label = lint.VISIT_FIELDS[name]
        keys = [key for where, _, key in rows if where == f"Visit: {label}"]
        found = visit_hosts(con, entry.question_id, hosts, name)
        thin = name == "see" and len(found) < need
        if not keys or thin or lint.words(str(block.get(name, ""))) < rules[name][0]:
            where = f"Visit: {label}"
            problem = f"{len(found)} sites behind it (want {need}); " if thin else ""
            problem += "the line is missing" if not keys else "make it concrete: name what a visitor sees"
            gaps[f"visit:{name}"] = Gap(f"visit:{name}", "visit", where, problem, keys, visit_question(ask_id))

    for p in lint.lint(text, [], set()):
        m = WORDS.match(p.message)
        if not m or int(m.group(1)) <= int(m.group(3)):
            continue
        if p.where in SECTION_LIMITS or p.where.startswith("Visit: "):
            keys = [key for where, _, key in rows if where == p.where and not by_key[key][1].startswith("**")]
            gaps[f"length:{p.where}"] = Gap(f"length:{p.where}", "length", p.where, p.message, keys)

    if (latest := review.latest(slug)) is not None:
        order = {key: n for n, (*_, key) in enumerate(rows)}
        for told in latest.repeats:
            pair = [k for k in (locate(rows, q) for q in (told.first, told.second)) if k]
            if len(set(pair)) < 2 or any(by_key[k][0] not in SECTION_LIMITS for k in pair):
                continue
            first, second = sorted(pair, key=order.get)
            problem = f"tells again what “{plain(by_key[first][1])[:80]}” already told"
            gaps[f"repeat:{second}"] = Gap(f"repeat:{second}", "repeat", by_key[second][0], problem, [second])
    return list(gaps.values())


def visit_question(ask_id: str) -> str:
    return visit.QUESTIONS[ask_id] + " Name each place or detail."


def locate(rows: list[tuple[str, str, str]], quote: str) -> str | None:
    want = plain(quote).rstrip(".").lower()
    return next((key for _, s, key in rows if want and want in plain(s).lower()), None)


def saved(question_id: str) -> dict:
    path = research_path(question_id)
    return json.loads(path.read_text()) if path.exists() else {"pages": [], "kept": [], "rejected": []}


def reload(con: duckdb.DuckDBPyConnection, question_id: str) -> None:
    """Load the gap claims (g001…) again: `atlas story` reloading the story's claims drops them."""
    if kept := saved(question_id)["kept"]:
        research.load(con, question_id, kept, [], prefix="g")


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
    countries = {c.iso2: c.name for c in config.scope().countries}
    store = saved(question.id)
    before = set(store["pages"])
    for name in (f"{question.id}.json", f"{question.id}.visit.json"):
        path = workbench() / "research" / name
        before |= set(json.loads(path.read_text())["pages"]) if path.exists() else set()
    leads, _ = llm.chat_json(
        con,
        llm.prompt("gaps_find"),
        {
            "place": question.place,
            "country": countries.get(question.country, question.country),
            "title": lint.split_entry(entry.path.read_text())[0].get("title", slug),
            "gaps": "\n".join(f"{g.id}: {g.ask} ({g.problem})" for g in gaps if g.ask),
            "read": "\n".join(sorted({read.host(u) for u in before})) or "(none)",
        },
        read.Leads,
        step="gaps_find",
        entity=slug,
        client=client or llm.ClaudeCode(),
        tools=["WebSearch"],
        allowed=["WebSearch"],
    )
    found = [read.Page(url=u) for u in urls] + [read.Page(url=lead.url, title=lead.title) for lead in leads.leads]
    pages = [p for p in found if p.url in urls or (p.url not in before and not read.blocked(p.url))]
    pages = list({p.url: p for p in pages}.values())[: config.settings()["gaps"]["max_pages"] + len(urls)]
    kept, rejected = read.read(
        con, question, None, pages, http=http, client=reader, progress=progress, asks=asks, topic="gap"
    )
    start = len(store["kept"])
    for n, c in enumerate(kept, start=start + 1):
        c["position"] = n
    store = {
        "pages": store["pages"] + [p.url for p in pages if p.url not in store["pages"]],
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


def revise(con: duckdb.DuckDBPyConnection, slug: str, gaps: list[Gap], new_refs: list[str], *, client=None) -> int:
    """Opus closes the gaps with the smallest change to the listed sentences."""
    entry = entries.get(con, slug)
    text = entry.path.read_text()
    rows = {key: (where, s) for where, s, key in keyed(text)}
    keys = list(dict.fromkeys(k for g in gaps for k in g.keys if k in rows))
    if not keys:
        return 0
    hosts = claim_hosts(con, entry.question_id)
    refs = list(dict.fromkeys([r for k in keys for r in lint.markers(rows[k][1])] + new_refs))
    claims = con.execute(
        "SELECT id, summary FROM claim_groups WHERE question_id = ? ORDER BY id", [entry.question_id]
    ).fetchall()
    allowed = [
        (ref, summary)
        for gid, summary in claims
        if not read.blocked(f"https://{hosts.get(ref := gid.removeprefix(entry.question_id + ':'), '')}/")
    ]
    fixes, _ = llm.chat_json(
        con,
        llm.prompt("revise"),
        {
            "title": slug,
            "text": text,
            "gaps": "\n".join(f"- {g.id} | {g.kind} | {g.where}: {g.problem}" for g in gaps),
            "sentences": "\n".join(f"- {k} | {rows[k][0]} | {rows[k][1]}" for k in keys),
            "evidence": verify.evidence_for(con, entry.question_id, refs),
            "claims": "\n".join(f"{ref} {summary}" for ref, summary in allowed),
        },
        repair.Fixes,
        step="revise",
        entity=slug,
        client=client,
    )
    fixes.fixes = [
        f.model_copy(update={"text": draft.normalise_markers(f.text)}) if f.text else f
        for f in fixes.fixes
        if f.key in rows
    ]
    new_text, done = repair.apply(text, {k: rows[k][1] for k in keys}, fixes.fixes)
    if done:
        entry.path.write_text(new_text)
    return done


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
        "## Found at the end of the run",
        "",
    ]
    for g in found:
        lines.append(f"- {g.kind}, {g.where}: {g.problem}" + (f" ({g.found} new claims)" if g.ask else ""))
        lines += [f"  - {u}" for u in g.pages]
    path.write_text("\n".join(lines) + "\n")
    path.with_suffix(".json").write_text(
        json.dumps({"found": [asdict(g) for g in found], "left": [asdict(g) for g in left]}, ensure_ascii=False)
    )
    return path


def fill(
    con: duckdb.DuckDBPyConnection,
    slug: str,
    *,
    http: Http,
    urls: list[str] = (),
    client=None,
    reader=None,
    reviser=None,
    progress=None,
) -> tuple[Path, list[Gap]]:
    """One round: find the gaps, research those that need evidence, revise, verify and repair, report what is left."""
    entry = entries.get(con, slug)
    reload(con, entry.question_id)
    review.review(con, slug, client=reviser)
    found = find(con, slug)
    if not found and not urls:
        return report(slug, entry.path.read_text(), [], [], 0, []), []
    new_refs = research_gaps(
        con, slug, found, http=http, urls=list(urls), client=client, reader=reader, progress=progress
    )
    revised = revise(con, slug, [g for g in found if g.kind != "repeat"], new_refs, client=reviser)
    if revised:
        repair.verify_and_repair(con, slug, reuse=verify.latest_results(con, slug))
    left = find(con, slug)
    pages = sorted({u for g in found for u in g.pages})
    return report(slug, entry.path.read_text(), found, left, revised, pages), left
