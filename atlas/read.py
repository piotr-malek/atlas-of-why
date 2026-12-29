import json
import os
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from urllib.parse import urlparse

import duckdb
from pydantic import BaseModel, Field, ValidationError

from atlas import config, dig, gather, llm, quotes, research
from atlas import plan as plans
from atlas.http import Http
from atlas.webtext import fetch
from atlas.workbench import workbench

READERS = ("gemma", "haiku")
KIND = {"scholarly": "scholarly", "official": "official", "press": "press", "wikipedia": "wikipedia"}


@dataclass
class Page:
    url: str
    title: str | None = None
    text: str | None = None
    family: str | None = None
    look_for: list[str] = field(default_factory=list)


class Read(BaseModel):
    question_ids: list[str]
    claim: str
    quote: str


class Reads(BaseModel):
    claims: list[Read]


class Lead(BaseModel):
    url: str
    title: str
    why: str
    answers: list[str] = Field(description="question ids it should answer")


class Leads(BaseModel):
    leads: list[Lead]


def host(url: str) -> str:
    return (urlparse(url).hostname or "").removeprefix("www.")


def blocked(url: str) -> bool:
    return host(url) in config.settings()["read"]["blocked_hosts"]


def reader_client() -> llm.Ollama | llm.ClaudeCode:
    """The local model unless ATLAS_READER (set by --reader) or [read] reader asks for Haiku."""
    name = os.environ.get("ATLAS_READER") or config.settings()["read"]["reader"]
    if name not in READERS:
        raise ValueError(f"unknown reader {name!r}: use one of {', '.join(READERS)}")
    return llm.ClaudeCode() if name == "haiku" else llm.Ollama()


def chunks(text: str, size: int) -> list[str]:
    out, current = [], ""
    for para in text.split("\n\n"):
        if current and len(current) + len(para) > size:
            out.append(current)
            current = ""
        current += para + "\n\n"
    if current.strip():
        out.append(current)
    return out


def passages(text: str, look_for: list[str]) -> list[str]:
    """The page in reader-sized pieces; of a book too long to read whole, the pieces that hold most of the words."""
    settings = config.settings()["read"]
    if len(text) <= settings["max_chars"] or not look_for:
        return chunks(text[: settings["max_chars"]], settings["chunk_chars"])
    pieces = chunks(text, settings["chunk_chars"])
    words = [w.lower() for w in look_for]
    hits = {i: sum(min(piece.lower().count(w), 3) for w in words) for i, piece in enumerate(pieces)}
    best = sorted((i for i in hits if hits[i]), key=lambda i: -hits[i])
    return [pieces[i] for i in sorted(best[: settings["max_chars"] // settings["chunk_chars"]])]


def find(con: duckdb.DuckDBPyConnection, question: dig.Question, story_plan, *, client=None) -> list[Page]:
    """Claude with web search only: the URLs most likely to answer the plan; it reads nothing."""
    countries = {c.iso2: c.name for c in config.scope().countries}
    leads, _ = llm.chat_json(
        con,
        llm.prompt("find"),
        {
            "question": question.text,
            "place": question.place,
            "country": countries.get(question.country, question.country),
            "plan": plans.text(story_plan),
        },
        Leads,
        step="find",
        entity=question.id,
        client=client or llm.ClaudeCode(),
        tools=["WebSearch"],
        allowed=["WebSearch"],
    )
    return [Page(url=lead.url, title=lead.title) for lead in leads.leads]


def read(
    con: duckdb.DuckDBPyConnection,
    question: dig.Question,
    story_plan,
    pages: list[Page],
    *,
    http: Http,
    client=None,
    progress=None,
    asks: dict[str, str] | None = None,
    topic: str = "reader_question",
    prompt: str = "read",
    around: int = 0,
) -> tuple[list[dict], list[dict]]:
    """The reader (gemma or Haiku) goes through every page; code keeps a claim only if its quote is there."""
    settings = config.settings()["read"]
    widen = config.settings()["thresholds"]["span_widen_sentences"]
    fuzzy = config.settings()["thresholds"]["quote_fuzzy_min"]
    sections = plans.section_of(story_plan) if asks is None else {}
    ids = plans.question_ids(story_plan) if asks is None else asks
    questions = "\n".join(f"{qid}: {q}" for qid, q in ids.items())
    client = client or reader_client()
    kept: list[dict] = []
    rejected: list[dict] = []
    seen: set[str] = set()
    waiting: deque = deque()

    def ask(entity: str, passage: str) -> Reads:
        reads, _ = llm.chat_json(
            con.cursor(),
            llm.prompt(prompt),
            {"question": question.text, "questions": questions, "passage": passage},
            Reads,
            step="read",
            entity=entity,
            num_ctx=settings["num_ctx"],
            client=client,
        )
        return reads

    def take(n: int, page: Page, title: str | None, text: str, jobs: list) -> None:
        kind = KIND.get(page.family or gather.family_of(page.url)[0], "other")
        for i, job in enumerate(jobs):
            try:
                reads = job.result()
            except ValidationError as error:
                reason = f"passage {i}: reader answer unusable ({str(error).splitlines()[1].strip()[:120]})"
                rejected.append({"url": page.url, "claim": "", "quote": "", "reason": reason, "score": 0})
                continue
            for r in reads.claims:
                match = quotes.find(r.quote, text, fuzzy)
                row = {"claim": r.claim, "url": page.url, "title": title or page.url, "quote": r.quote}
                if not match.ok:
                    rejected.append({**row, "reason": match.reason, "score": match.score})
                    continue
                answers = [a for a in r.question_ids if a in sections or a in ids or a.startswith("q")]
                found_topic = next((sections[a] for a in answers if a in sections), topic)
                span = quotes.widen(text, match.span, r.claim, widen)
                span = quotes.around(text, span, around) if around else span
                kept.append(
                    {
                        **row,
                        "source_kind": kind,
                        "topic": found_topic,
                        "answers": answers,
                        "span": span,
                        "score": match.score,
                    }
                )
        if progress:
            progress(n, len(pages), len(kept))

    pool = ThreadPoolExecutor(settings["haiku_workers"] if isinstance(client, llm.ClaudeCode) else 1)
    try:
        for n, page in enumerate(pages, start=1):
            if page.url in seen:
                continue
            seen.add(page.url)
            if blocked(page.url):
                rejected.append({"url": page.url, "claim": "", "quote": "", "reason": "blocked host", "score": 0})
                continue
            text, title = page.text, page.title
            if text is None:
                fetched = fetch(http, page.url)
                text, title = (fetched.text, title or fetched.title) if fetched else (None, title)
            if not text:
                reason = "page not fetchable"
                rejected.append({"url": page.url, "claim": "", "quote": "", "reason": reason, "score": 0})
                continue
            parts = passages(text, page.look_for)
            jobs = [pool.submit(ask, f"{question.id}:{page.url}#{i}", part) for i, part in enumerate(parts)]
            waiting.append((n, page, title, text, jobs))
            while waiting and all(job.done() for job in waiting[0][-1]):
                take(*waiting.popleft())
        while waiting:
            take(*waiting.popleft())
    finally:
        pool.shutdown(cancel_futures=True)
    return dedupe(con, question, kept, client=client), rejected


def dedupe(con: duckdb.DuckDBPyConnection, question: dig.Question, kept: list[dict], client=None) -> list[dict]:
    """Drop a claim that says what an earlier one already says (bge-m3 cosine)."""
    if not kept:
        return kept
    if isinstance(client, llm.ClaudeCode):
        client = None  # embeddings always come from the local bge-m3
    import numpy as np

    from atlas import embed

    vectors = np.asarray(
        embed.embed(con, [c["claim"] for c in kept], step="read_dedupe", entity=question.id, client=client),
        dtype=np.float32,
    )
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    limit = config.settings()["read"]["duplicate_cosine"]
    out, chosen = [], []
    for i, c in enumerate(kept):
        if chosen and float((vectors[chosen] @ vectors[i]).max()) >= limit:
            continue
        chosen.append(i)
        out.append(c)
    return out


def more(
    con: duckdb.DuckDBPyConnection,
    question: dig.Question,
    asks: dict[str, str],
    before: set[str],
    *,
    entity: str,
    title: str,
    http: Http,
    urls: list[str] = (),
    topic: str,
    client=None,
    reader=None,
    progress=None,
) -> tuple[list[dict], list[dict], list[str]]:
    """Sonnet searches for pages that answer what the reading so far left open; gemma reads the new ones."""
    countries = {c.iso2: c.name for c in config.scope().countries}
    leads, _ = llm.chat_json(
        con,
        llm.prompt("gaps_find"),
        {
            "place": question.place,
            "country": countries.get(question.country, question.country),
            "title": title,
            "gaps": "\n".join(f"{k}: {q}" for k, q in asks.items()),
            "read": "\n".join(sorted({host(u) for u in before})) or "(none)",
        },
        Leads,
        step="gaps_find",
        entity=entity,
        client=client or llm.ClaudeCode(),
        tools=["WebSearch"],
        allowed=["WebSearch"],
    )
    found = [Page(url=u) for u in urls] + [Page(url=lead.url, title=lead.title) for lead in leads.leads]
    pages = [p for p in found if p.url in urls or (p.url not in before and not blocked(p.url))]
    pages = list({p.url: p for p in pages}.values())[: config.settings()["gaps"]["max_pages"] + len(urls)]
    kept, rejected = read(
        con, question, None, pages, http=http, client=reader, progress=progress, asks=asks, topic=topic
    )
    return kept, rejected, [p.url for p in pages]


def uncovered(story_plan, kept: list[dict]) -> dict[str, str]:
    """The plan's questions that no kept claim answers."""
    answered = {a for c in kept for a in c["answers"]}
    return {qid: q for qid, q in plans.question_ids(story_plan).items() if qid not in answered}


def save(question_id: str, kept: list[dict], rejected: list[dict], pages: list[Page]) -> None:
    folder = workbench() / "research"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{question_id}.json").write_text(
        json.dumps({"pages": [p.url for p in pages], "kept": kept, "rejected": rejected}, ensure_ascii=False, indent=1)
    )


def research_question(
    con: duckdb.DuckDBPyConnection,
    question: dig.Question,
    story_plan,
    *,
    http: Http,
    client=None,
    reader=None,
    progress=None,
) -> dict:
    """Sonnet's search leads plus the free local sources, all read by the local model; replaces the claims."""
    asks = [*plans.question_ids(story_plan).values(), *question.assumptions]
    docs = gather.local(
        con,
        question,
        http,
        titles=story_plan.wikipedia_titles,
        queries=story_plan.search_queries,
        asks=asks,
        client=reader,
    )
    pages = [Page(url=d.url, title=d.title, text=d.text, family=d.family) for d in docs]
    pages += find(con, question, story_plan, client=client)
    kept, rejected = read(con, question, story_plan, pages, http=http, client=reader, progress=progress)
    if asks_left := uncovered(story_plan, kept):
        extra, extra_rejected, urls = more(
            con,
            question,
            asks_left,
            {p.url for p in pages},
            entity=question.id,
            title=question.text,
            http=http,
            topic="reader_question",
            client=client,
            reader=reader,
            progress=progress,
        )
        sections = plans.section_of(story_plan)
        for c in extra:
            c["topic"] = next((sections[a] for a in c["answers"] if a in sections), "reader_question")
        kept = dedupe(con, question, kept + extra, client=reader)
        rejected += extra_rejected
        pages += [Page(url=u) for u in urls]
    research.load(con, question.id, kept, rejected)
    save(question.id, kept, rejected, pages)
    return {"pages": len({p.url for p in pages}), "claims": len(kept), "rejected": len(rejected)}
