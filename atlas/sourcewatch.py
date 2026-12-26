import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

import duckdb
import httpx

from atlas import alerts, config, openalex, quotes, webtext, wiki
from atlas.contracts.claims import CHECK_COLUMNS, ClaimsFile
from atlas.http import Http

REVERIFY_LABEL = "re-verify"
KEEP_DAYS = 366
CDX = "https://web.archive.org/cdx/search/cdx"
MAX_SNAPSHOTS = 8
TIMEOUT_S = 60  # keralatourism.org answers in about 25 s
MISSING = ("gone", "dead")
FOOTNOTE = re.compile(r"\\?\[\d+(?:\\?\](?::\s?\d+(?:[-–,]\s?\d+)*)?|\\?$)")  # "[8]", "\[1\]: 162", a cut "\[8"


@dataclass(frozen=True)
class Source:
    text: str | None
    refused: bool = False


@dataclass(frozen=True)
class Check:
    slug: str
    claim_id: str
    url: str
    status: str
    match_score: float
    checked_at: datetime


def wikipedia_page(url: str) -> tuple[str, str] | None:
    parts = urlsplit(url)
    if not parts.hostname or not parts.hostname.endswith(("wikipedia.org", "wikivoyage.org")):
        return None
    if parts.path.startswith("/wiki/"):
        return parts.hostname, unquote(parts.path.removeprefix("/wiki/")).replace("_", " ")
    title = parse_qs(parts.query).get("title")
    return (parts.hostname, title[0].replace("_", " ")) if title else None


def read_page(http: Http, url: str) -> Source:
    """A page's text; refused when the host blocks us or is down, which says nothing about the quote."""
    try:
        response = http.get(url, retries=1, timeout_s=TIMEOUT_S)
    except httpx.HTTPError as error:
        return Source(None, refused="not known" not in str(error))  # DNS: the host no longer exists
    page = webtext.page(response)
    text = page.text if page else None
    if page and page.kind == "html":
        text = f"{text}\n\n{webtext.visible_text(response.content)}"
    return Source(text, refused=response.status_code not in (200, 404, 410))


def read_paper(http: Http, url: str) -> Source:
    """A DOI opens a summary page, but gather read the abstract and an open copy found through OpenAlex."""
    parts = [read_page(http, url)]
    try:
        found = openalex.by_doi(http, url)
    except httpx.HTTPError:
        found = None
        parts.append(Source(None, refused=True))
    if found:
        work, copies = found
        parts.append(Source(work.abstract or None))
        parts += [
            read_page(http, copy) if webtext.robots_ok(http, copy) else Source(None, refused=True) for copy in copies
        ]
    text = "\n\n".join(p.text for p in parts if p.text)
    return Source(text or None, refused=any(p.refused for p in parts))


def current_text(http: Http, url: str) -> Source:
    page = wikipedia_page(url)
    if page:
        found = wiki.article(http, *page)
        if not found:
            return Source(None)
        rendered = read_page(http, f"https://{page[0]}/wiki/{quote(page[1].replace(' ', '_'))}")
        return Source(f"{found.text}\n\n{rendered.text or ''}", refused=rendered.refused)
    if urlsplit(url).hostname == "doi.org":
        return read_paper(http, url)
    return read_page(http, url)


def find(cited: str, url: str, text: str, fuzzy: float) -> quotes.Match:
    if wikipedia_page(url):  # footnote numbers shift with every added reference
        cited, text = FOOTNOTE.sub("", cited), FOOTNOTE.sub("", text)
    return quotes.find(cited, text, fuzzy)


def load_claims(folder: Path) -> list[ClaimsFile]:
    return [ClaimsFile.model_validate_json(p.read_text()) for p in sorted(folder.glob("*.json"))]


def check(files: list[ClaimsFile], fetch: Callable[[str], Source], now: datetime) -> list[Check]:
    fuzzy = config.settings()["thresholds"]["quote_fuzzy_min"]
    sources: dict[str, Source] = {}
    out = []
    for f in files:
        for citation in f.citations:
            for claim in citation.claims:
                url = claim.source.url
                if url not in sources:
                    try:
                        sources[url] = fetch(url)
                    except httpx.HTTPError:
                        sources[url] = Source(None, refused=True)
                    except Exception:  # a page that breaks a parser marks its quotes dead, not the run
                        sources[url] = Source(None)
                source = sources[url]
                match = find(claim.quote, url, source.text, fuzzy) if source.text else None
                if match and match.ok:
                    status = "present"
                elif source.refused:
                    status = "blocked"
                else:
                    status = "gone" if match else "dead"
                out.append(Check(f.slug, claim.claim_id, url, status, match.score if match else 0.0, now))
    return out


def archived_copy(http: Http, url: str, cited: list[str], fuzzy: float) -> str | None:
    """The newest Wayback snapshot, one tried per year, that still holds every cited quote."""
    params = {"url": url, "filter": "statuscode:200", "collapse": "timestamp:4", "fl": "timestamp,original"}
    try:
        response = http.get(CDX, params=params, retries=1, timeout_s=60)
    except httpx.HTTPError:
        return None
    if response.status_code != 200:
        return None
    rows = [line.split() for line in response.text.splitlines() if line.count(" ") == 1]
    for timestamp, original in rows[::-1][:MAX_SNAPSHOTS]:
        snapshot = f"https://web.archive.org/web/{timestamp}/{original}"
        text = read_page(http, snapshot).text
        if text and all(find(quote_, url, text, fuzzy).ok for quote_ in cited):
            return snapshot
    return None


def archived_copies(http: Http, files: list[ClaimsFile], checks: list[Check]) -> dict[str, str]:
    fuzzy = config.settings()["thresholds"]["quote_fuzzy_min"]
    cited = {(f.slug, c.claim_id): c.quote for f in files for citation in f.citations for c in citation.claims}
    missing: dict[str, list[str]] = {}
    for c in checks:
        if c.status in MISSING and not wikipedia_page(c.url):
            missing.setdefault(c.url, []).append(cited[c.slug, c.claim_id])
    found = {url: archived_copy(http, url, texts, fuzzy) for url, texts in missing.items()}
    return {url: copy for url, copy in found.items() if copy}


def append(path: Path, checks: list[Check], now: datetime) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    cols = ", ".join(f"{name} {kind}" for name, kind in CHECK_COLUMNS.items())
    con.execute(f"CREATE TABLE t ({cols})")
    if path.exists():
        con.execute(f"INSERT INTO t SELECT * FROM read_parquet('{path}')")
    con.execute("DELETE FROM t WHERE checked_at < ?", [now - timedelta(days=KEEP_DAYS)])
    if checks:
        con.executemany(
            "INSERT INTO t VALUES (?, ?, ?, ?, ?, ?)",
            [(c.slug, c.claim_id, c.url, c.status, c.match_score, c.checked_at) for c in checks],
        )
    tmp = path.with_name(path.name + ".tmp")
    con.execute(f"COPY (SELECT * FROM t ORDER BY checked_at, slug, claim_id) TO '{tmp}' (FORMAT parquet)")
    con.close()
    tmp.replace(path)


def report(
    checks: list[Check], gh: alerts.Gh = alerts.run_gh, copies: dict[str, str] | None = None
) -> dict[str, int | None]:
    """One open re-verify issue per entry with a quote gone or a page dead; closed when all quotes are back."""
    by_slug: dict[str, list[Check]] = {}
    for c in checks:
        by_slug.setdefault(c.slug, []).append(c)
    alerts._ensure_label(gh, REVERIFY_LABEL, "FBCA04")
    issues = {}
    for slug, items in by_slug.items():
        missing = [c for c in items if c.status in MISSING]
        found = json.loads(
            gh(
                [
                    "issue",
                    "list",
                    "--state",
                    "open",
                    "--label",
                    REVERIFY_LABEL,
                    "--search",
                    f"{slug} in:title",
                    "--json",
                    "number,title",
                ]
            )
            or "[]"
        )
        number = next((i["number"] for i in found if i["title"] == f"Re-verify: {slug}"), None)
        if missing:
            body = "\n".join(f"- `{c.claim_id}` {c.status}: {c.url}" for c in missing)
            archived = "".join(
                f"- Archived copy with the quotes: `{url}` → {copies[url]}\n"
                for url in dict.fromkeys(c.url for c in missing)
                if copies and url in copies
            )
            archived = f"{archived}\n" if archived else ""
            text = (
                f"Source watch found {len(missing)} cited quotes missing:\n\n{body}\n\n"
                f"{archived}"
                "The story stands: a source that was there at the time of writing stays cited. Point its link at an "
                "archived copy under `links` in `config/source_titles.yaml`, then `atlas publish` the entry."
            )
            if number:
                gh(["issue", "comment", str(number), "--body", text])
            else:
                created = gh(
                    ["issue", "create", "--title", f"Re-verify: {slug}", "--label", REVERIFY_LABEL, "--body", text]
                )
                number = alerts._number_from(created)
        elif number:
            gh(["issue", "close", str(number), "--comment", "No cited quote is missing any more."])
            number = None
        issues[slug] = number
    return issues


def run(
    root: Path, claims_dir: Path, http: Http, now: datetime | None = None, gh: alerts.Gh = alerts.run_gh
) -> list[Check]:
    now = now or datetime.now(UTC)
    files = load_claims(claims_dir)
    checks = check(files, lambda url: current_text(http, url), now)
    append(root / "raw" / "sources" / "checks.parquet", checks, now)
    if files:
        report(checks, gh, archived_copies(http, files, checks))
    return checks
