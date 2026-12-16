import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import duckdb

from atlas import alerts, config, quotes, webtext, wiki
from atlas.contracts.claims import CHECK_COLUMNS, ClaimsFile
from atlas.http import Http

REVERIFY_LABEL = "re-verify"
KEEP_DAYS = 366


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
    if not parts.hostname or not parts.hostname.endswith("wikipedia.org"):
        return None
    if parts.path.startswith("/wiki/"):
        return parts.hostname, unquote(parts.path.removeprefix("/wiki/")).replace("_", " ")
    title = parse_qs(parts.query).get("title")
    return (parts.hostname, title[0].replace("_", " ")) if title else None


def current_text(http: Http, url: str) -> str | None:
    page = wikipedia_page(url)
    if page:
        found = wiki.article(http, *page)
        return found.text if found else None
    fetched = webtext.fetch(http, url)
    return fetched.text if fetched else None


def load_claims(folder: Path) -> list[ClaimsFile]:
    return [ClaimsFile.model_validate_json(p.read_text()) for p in sorted(folder.glob("*.json"))]


def check(files: list[ClaimsFile], fetch: Callable[[str], str | None], now: datetime) -> list[Check]:
    fuzzy = config.settings()["thresholds"]["quote_fuzzy_min"]
    texts: dict[str, str | None] = {}
    out = []
    for f in files:
        for citation in f.citations:
            for claim in citation.claims:
                url = claim.source.url
                if url not in texts:
                    try:
                        texts[url] = fetch(url)
                    except Exception:  # a failing host marks its quotes dead, not the run
                        texts[url] = None
                text = texts[url]
                if text is None:
                    out.append(Check(f.slug, claim.claim_id, url, "dead", 0.0, now))
                    continue
                match = quotes.find(claim.quote, text, fuzzy)
                out.append(Check(f.slug, claim.claim_id, url, "present" if match.ok else "gone", match.score, now))
    return out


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


def report(checks: list[Check], gh: alerts.Gh = alerts.run_gh) -> dict[str, int | None]:
    """One open re-verify issue per entry with a quote gone or a page dead; closed when all quotes are back."""
    by_slug: dict[str, list[Check]] = {}
    for c in checks:
        by_slug.setdefault(c.slug, []).append(c)
    alerts._ensure_label(gh, REVERIFY_LABEL, "FBCA04")
    issues = {}
    for slug, items in by_slug.items():
        missing = [c for c in items if c.status != "present"]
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
            text = (
                f"Source watch found {len(missing)} cited quotes missing:\n\n{body}\n\n"
                "Run `atlas sync`, then re-verify."
            )
            if number:
                gh(["issue", "comment", str(number), "--body", text])
            else:
                created = gh(
                    ["issue", "create", "--title", f"Re-verify: {slug}", "--label", REVERIFY_LABEL, "--body", text]
                )
                number = alerts._number_from(created)
        elif number:
            gh(["issue", "close", str(number), "--comment", "Every cited quote is present again."])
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
        report(checks, gh)
    return checks
