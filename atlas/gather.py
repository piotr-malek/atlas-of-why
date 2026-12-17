import hashlib
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import urlsplit

import duckdb
import numpy as np

from atlas import config, db, dig, embed, openalex, runs, webtext, wiki
from atlas.http import Http

KINDS = ["wikipedia", "wikivoyage", "references", "press", "openalex", "gazetteer"]
FAMILY_ORDER = ["official", "scholarly", "ngo", "historical", "press", "other", "travel", "wikipedia"]
WIKI_LICENSE = "CC BY-SA 4.0"


@dataclass
class Doc:
    kind: str
    url: str
    title: str | None
    text: str
    family: str
    family_rule: str | None = None
    lang: str | None = None
    oldid: int | None = None
    license: str | None = None
    robots_ok: bool | None = None
    wayback_url: str | None = None


@dataclass
class Context:
    http: Http
    question: dig.Question
    titles: list[str] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)
    briefs: list[config.Brief] = field(default_factory=list)
    links: list[tuple[str, str | None]] = field(default_factory=list)
    hotspot: dict = field(default_factory=dict)
    linked: dict[str, dict] = field(default_factory=dict)
    rank: Callable[[list[str]], list[float]] | None = None


def source_id(question_id: str, url: str) -> str:
    return f"{question_id}:{hashlib.sha1(url.encode()).hexdigest()[:10]}"


def family_of(url: str) -> tuple[str, str | None]:
    return config.source_families().family_of(urlsplit(url).hostname or "")


def _graph(ctx: Context) -> None:
    if not ctx.hotspot:
        ctx.hotspot = wiki.entities(ctx.http, [ctx.question.qid]).get(ctx.question.qid, {})
        ctx.linked = wiki.entities(ctx.http, wiki.linked_qids(ctx.hotspot)) if ctx.hotspot else {}


def _wiki_doc(ctx: Context, site: str, title: str, kind: str, family: str, references: bool = False) -> Doc | None:
    article = wiki.article(ctx.http, site, title)
    if article is None:
        return None
    if references:
        per_article = config.settings()["gather"]["references_per_article"]
        ctx.links += wiki.reference_urls(wiki.external_links(ctx.http, site, article.revid))[:per_article]
    return Doc(
        kind=kind,
        url=article.url,
        title=article.title,
        text=article.text,
        family=family,
        family_rule=site,
        lang=article.lang,
        oldid=article.revid,
        license=WIKI_LICENSE,
    )


def wikipedia_docs(ctx: Context) -> Iterator[Doc]:
    _graph(ctx)
    country = next(c for c in config.scope().countries if c.iso2 == ctx.question.country)
    own = wiki.sitelinks(ctx.hotspot)
    topical = set(wiki.linked_qids(ctx.hotspot, [p for p in wiki.GRAPH_PROPERTIES if p not in wiki.ADMIN_PROPERTIES]))
    first: list[tuple[str, str]] = []
    main = own.get("en.wikipedia.org") or ctx.question.enwiki_title
    if main:
        first.append(("en.wikipedia.org", main))
    local = [(f"{w}.wikipedia.org", own[f"{w}.wikipedia.org"]) for w in country.wikis if f"{w}.wikipedia.org" in own]
    local.sort(key=lambda item: wiki.page_length(ctx.http, *item), reverse=True)
    first += local[:2]
    for item in first:
        if doc := _wiki_doc(ctx, *item, kind="wikipedia", family="wikipedia", references=True):
            yield doc
    linked = [
        (title, qid in topical)
        for qid, entity in ctx.linked.items()
        if (title := wiki.sitelinks(entity).get("en.wikipedia.org"))
    ]
    pool: dict[str, bool] = {}
    for title, references in [
        *[item for item in linked if item[1]],
        *[(title, False) for title in ctx.titles],
        *[item for item in linked if not item[1]],
        *[(title, False) for title in (wiki.links(ctx.http, "en.wikipedia.org", main) if main and ctx.rank else [])],
    ]:
        pool.setdefault(title, references)
    described: dict[str, str] = {}
    references: dict[str, bool] = {}
    for asked, (title, description) in wiki.descriptions(ctx.http, "en.wikipedia.org", list(pool)).items():
        if title != main and title not in described:
            described[title] = description
            references[title] = pool[asked]
    candidates = list(described)
    if ctx.rank and candidates:
        scores = ctx.rank([f"{title}: {described[title]}".rstrip(": ") for title in candidates])
        local = [country.name in f"{title} {described[title]}" for title in candidates]
        order = sorted(range(len(candidates)), key=lambda i: (not local[i], -scores[i]))
        candidates = [candidates[i] for i in order]
    for title in candidates:
        if doc := _wiki_doc(ctx, "en.wikipedia.org", title, "wikipedia", "wikipedia", references=references[title]):
            yield doc


def wikivoyage_docs(ctx: Context) -> Iterator[Doc]:
    _graph(ctx)
    for entity in [ctx.hotspot, *ctx.linked.values()]:
        if title := wiki.sitelinks(entity).get("en.wikivoyage.org"):
            family, _ = family_of("https://en.wikivoyage.org/")
            if doc := _wiki_doc(ctx, "en.wikivoyage.org", title, kind="wikivoyage", family=family):
                yield doc


def _web_doc(ctx: Context, kind: str, url: str, archived: str | None) -> Doc | None:
    if not webtext.robots_ok(ctx.http, url):
        return None
    page = webtext.fetch(ctx.http, url)
    if page is None and archived:
        page = webtext.fetch(ctx.http, archived)
    if page is None:
        return None
    family, rule = family_of(url)
    return Doc(
        kind=kind,
        url=url,
        title=page.title,
        text=page.text,
        family=family,
        family_rule=rule,
        robots_ok=True,
        wayback_url=archived,
    )


def reference_docs(ctx: Context) -> Iterator[Doc]:
    leads = [(s.url, None) for brief in ctx.briefs for s in brief.sources]
    ranked = sorted(ctx.links, key=lambda pair: FAMILY_ORDER.index(family_of(pair[0])[0]))
    done: set[str] = set()
    for url, archived in [*leads, *ranked]:
        if url not in done:
            done.add(url)
            if doc := _web_doc(ctx, "references", url, archived):
                yield doc


def press_docs(ctx: Context) -> Iterator[Doc]:
    settings = config.settings()["gather"]
    sites = settings["press_sites"].get("all", []) + settings["press_sites"].get(ctx.question.country, [])
    hits: dict[str, str] = {}
    for site in sites:
        for query in [ctx.question.place, *ctx.queries]:
            for url, text in webtext.wordpress_search(ctx.http, site, query, settings["press_per_query"]):
                hits.setdefault(url, text)
    urls = list(hits)
    if ctx.rank and urls:
        scores = ctx.rank([hits[url] for url in urls])
        ranked = sorted(zip(scores, urls, strict=True), key=lambda pair: -pair[0])
        urls = [url for score, url in ranked if score >= settings["press_min_cosine"]]
    for url in urls:
        if doc := _web_doc(ctx, "press", url, None):
            yield doc


def openalex_docs(ctx: Context) -> Iterator[Doc]:
    per_query = config.settings()["gather"]["openalex_per_query"]
    for query in ctx.queries:
        for work in openalex.search(ctx.http, query, per_query):
            text = f"# {work.title}\n\n{work.abstract}"
            full = None
            if work.open_license:
                for url in (work.pdf_url, work.landing_url):
                    if url and webtext.robots_ok(ctx.http, url) and (full := webtext.fetch(ctx.http, url)):
                        break
            yield Doc(
                kind="openalex",
                url=work.url,
                title=work.title,
                text=f"{text}\n\n{full.text}" if full else text,
                family="scholarly",
                family_rule="openalex.org",
                lang=work.lang,
                license=work.license,
                robots_ok=True if full else None,
            )


def windows(text: str, terms: list[str], width: int) -> str:
    spans: list[list[int]] = []
    pattern = re.compile("|".join(re.escape(t) for t in terms if t), re.IGNORECASE)
    for match in pattern.finditer(text):
        start, end = max(0, match.start() - width // 2), min(len(text), match.end() + width // 2)
        if spans and start <= spans[-1][1]:
            spans[-1][1] = end
        else:
            spans.append([start, end])
    return "\n\n[…]\n\n".join(text[s:e].strip() for s, e in spans)


def gazetteer_docs(ctx: Context) -> Iterator[Doc]:
    _graph(ctx)
    width = config.settings()["gather"]["gazetteer_window_chars"]
    terms = [ctx.question.place, *(t for t in [wiki.label(ctx.hotspot)] if t)]
    for brief in ctx.briefs:
        for gazetteer in brief.gazetteers:
            gid = gazetteer.archive_id
            response = ctx.http.get(f"https://archive.org/download/{gid}/{gid}_djvu.txt")
            if response.status_code != 200:
                continue
            text = windows(webtext.clean(response.text), terms, width)
            if len(text) >= config.settings()["gather"]["min_text_chars"]:
                yield Doc(
                    kind="gazetteer",
                    url=f"https://archive.org/details/{gid}",
                    title=f"{gazetteer.title} ({gazetteer.year})",
                    text=text,
                    family="historical",
                    family_rule="archive.org",
                    lang="en",
                    license="Public domain",
                )


GENERATORS = {
    "wikipedia": wikipedia_docs,
    "wikivoyage": wikivoyage_docs,
    "references": reference_docs,
    "press": press_docs,
    "openalex": openalex_docs,
    "gazetteer": gazetteer_docs,
}


def collect(ctx: Context) -> list[Doc]:
    settings = config.settings()["gather"]
    streams = {kind: GENERATORS[kind](ctx) for kind in KINDS}
    docs: list[Doc] = []
    seen: set[str] = set()

    def take(kind: str, limit: int) -> None:
        taken = 0
        while taken < limit and len(docs) < settings["max_sources"]:
            doc = next(streams[kind], None)
            if doc is None:
                return
            if doc.url in seen:
                continue
            seen.add(doc.url)
            docs.append(doc)
            taken += 1

    for kind in KINDS:
        take(kind, settings["budget"][kind])
    open_kinds = list(KINDS)
    while open_kinds and len(docs) < settings["max_sources"]:
        for kind in list(open_kinds):
            before = len(docs)
            take(kind, 1)
            if len(docs) == before:
                open_kinds.remove(kind)
    return docs


def store(con: duckdb.DuckDBPyConnection, question_id: str, docs: list[Doc]) -> int:
    folder = db.data_dir() / "sources" / question_id
    folder.mkdir(parents=True, exist_ok=True)
    fetched_at = datetime.now(UTC).replace(tzinfo=None)
    rows = []
    for doc in docs:
        sid = source_id(question_id, doc.url)
        path = folder / f"{sid.split(':')[-1]}.md"
        path.write_text(doc.text)
        rows.append(
            (
                sid,
                question_id,
                doc.url,
                doc.title,
                doc.lang,
                doc.family,
                doc.family_rule,
                doc.oldid,
                doc.license,
                hashlib.sha256(doc.text.encode()).hexdigest()[:16],
                str(path.relative_to(db.data_dir())),
                doc.robots_ok,
                doc.wayback_url,
                fetched_at,
            )
        )
    con.execute("DELETE FROM chunks WHERE source_id IN (SELECT id FROM sources WHERE question_id = ?)", [question_id])
    con.execute("DELETE FROM sources WHERE question_id = ?", [question_id])
    if rows:
        con.executemany(
            "INSERT INTO sources (id, question_id, url, title, lang, family, family_rule, oldid, license, "
            "content_hash, text_path, robots_ok, wayback_url, fetched_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
    return len(rows)


def relevance(con: duckdb.DuckDBPyConnection, question: dig.Question, texts: list[str], client=None) -> list[float]:
    asks = [question.text, *dig.subquestions(con, question.id, ("sub", "assumption"))]
    vectors = embed.embed(con, asks + texts, step="gather_rank", entity=question.id, client=client)
    matrix = np.asarray(vectors, dtype=np.float32)
    matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-12)
    return (matrix[len(asks) :] @ matrix[: len(asks)].T).max(axis=1).tolist()


def gather(
    con: duckdb.DuckDBPyConnection, question: dig.Question, http: Http, *, refresh: bool = False, client=None
) -> int:
    existing = con.execute("SELECT count(*) FROM sources WHERE question_id = ?", [question.id]).fetchone()[0]
    if existing and not refresh:
        return existing
    ctx = Context(
        http=http,
        question=question,
        titles=dig.suggested_titles(con, question.id),
        queries=dig.subquestions(con, question.id, ("openalex_query",)),
        briefs=dig.briefs_for(question),
        rank=lambda texts: relevance(con, question, texts, client),
    )

    def work() -> tuple[object, None, None]:
        docs = collect(ctx)
        families: dict[str, int] = {}
        for doc in docs:
            families[doc.family] = families.get(doc.family, 0) + 1
        return {"sources": store(con, question.id, docs), "families": families}, None, None

    result = runs.run_once(
        con,
        step="gather",
        entity=question.id,
        key=runs.input_hash(question.id, config.settings()["gather"]),
        prompt_version=None,
        model=None,
        work=work,
        refresh=True,
    )
    return result.output["sources"]
