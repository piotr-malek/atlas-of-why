import json
from datetime import UTC, datetime

import duckdb
import httpx

from atlas import archive, sourcewatch
from atlas.contracts.claims import ClaimsFile
from atlas.http import Http

NOW = datetime(2026, 12, 14, 1, 17, tzinfo=UTC)
PAGE = "Kuttanad lies 1.2 to 3.0 metres below sea level. Farmers built bunds of mud and coconut trunks."


def claims_file(quotes: list[tuple[str, str]]) -> ClaimsFile:
    return ClaimsFile.model_validate(
        {
            "slug": "kuttanad",
            "title": "Why?",
            "question_id": "q1",
            "content_hash": "abc",
            "published": "2026-12-01",
            "citations": [
                {
                    "ref": "g1",
                    "claims": [
                        {
                            "claim_id": f"c{i}",
                            "claim": "x",
                            "quote": q,
                            "source": {"title": "t", "url": url, "family": "wikipedia"},
                        }
                        for i, (q, url) in enumerate(quotes)
                    ],
                }
            ],
        }
    )


class Gh:
    def __init__(self, open_issues=()):
        self.calls = []
        self.open_issues = list(open_issues)

    def __call__(self, args):
        self.calls.append(args)
        if args[:2] == ["issue", "list"]:
            return json.dumps(self.open_issues)
        if args[:2] == ["issue", "create"]:
            return "https://github.com/x/y/issues/42"
        return ""


def test_a_planted_missing_quote_opens_a_reverify_issue(tmp_path):
    files = [
        claims_file(
            [
                ("Kuttanad lies 1.2 to 3.0 metres below sea level", "https://a.org/page"),
                ("Farmers dug canals with elephants in 1820", "https://a.org/page"),
                ("anything at all from a dead page", "https://dead.org/x"),
            ]
        )
    ]
    fetched = []

    def fetch(url):
        fetched.append(url)
        return sourcewatch.Source(PAGE if url == "https://a.org/page" else None)

    checks = sourcewatch.check(files, fetch, NOW)
    assert [c.status for c in checks] == ["present", "gone", "dead"]
    assert fetched == ["https://a.org/page", "https://dead.org/x"]
    gh = Gh()
    issues = sourcewatch.report(checks, gh)
    assert issues == {"kuttanad": 42}
    create = next(c for c in gh.calls if c[:2] == ["issue", "create"])
    assert "re-verify" in create and "Re-verify: kuttanad" in create
    assert "c1" in create[-1] and "c2" in create[-1]


def test_an_open_issue_closes_when_every_quote_is_back():
    checks = sourcewatch.check(
        [claims_file([("Kuttanad lies 1.2 to 3.0 metres below sea level", "https://a.org/page")])],
        lambda u: sourcewatch.Source(PAGE),
        NOW,
    )
    gh = Gh([{"number": 7, "title": "Re-verify: kuttanad"}])
    assert sourcewatch.report(checks, gh) == {"kuttanad": None}
    assert ["issue", "close", "7", "--comment", "No cited quote is missing any more."] in gh.calls


def test_checks_append_and_prune_to_a_year(tmp_path):
    path = tmp_path / "checks.parquet"
    old = sourcewatch.Check("e", "c0", "u", "present", 100.0, datetime(2025, 1, 1, tzinfo=UTC))
    sourcewatch.append(path, [old], datetime(2025, 1, 1, tzinfo=UTC))
    new = sourcewatch.Check("e", "c0", "u", "gone", 50.0, NOW)
    sourcewatch.append(path, [new], NOW)
    rows = duckdb.sql(f"SELECT status FROM read_parquet('{path}')").fetchall()
    assert rows == [("gone",)]


def test_wikipedia_urls_resolve_to_a_page():
    assert sourcewatch.wikipedia_page("https://en.wikipedia.org/wiki/Salt_Lake_City,_Kolkata") == (
        "en.wikipedia.org",
        "Salt Lake City, Kolkata",
    )
    assert sourcewatch.wikipedia_page("https://ml.wikipedia.org/w/index.php?title=X_y&oldid=5") == (
        "ml.wikipedia.org",
        "X y",
    )
    assert sourcewatch.wikipedia_page("https://example.org/wiki/X") is None


def http_with(pages: dict[str, tuple[int, str]]) -> Http:
    def handler(request):
        url = str(request.url).split("?select=")[0]
        status, body = pages.get(url, (404, ""))
        kind = "application/json" if "api." in url else "text/html"
        return httpx.Response(status, text=body, headers={"content-type": kind})

    return Http(transport=httpx.MockTransport(handler), sleep=lambda s: None)


def test_a_refusing_host_is_blocked_and_raises_no_issue():
    http = http_with({"https://a.org/x": (403, "no")})
    files = [claims_file([("Farmers dug canals with elephants", "https://a.org/x")])]
    checks = sourcewatch.check(files, lambda u: sourcewatch.current_text(http, u), NOW)
    assert [c.status for c in checks] == ["blocked"]
    gh = Gh()
    assert sourcewatch.report(checks, gh) == {"kuttanad": None}
    assert not [c for c in gh.calls if c[:2] == ["issue", "create"]]


def test_a_missing_page_is_dead():
    checks = sourcewatch.check(
        [claims_file([("Farmers dug canals with elephants", "https://a.org/x")])],
        lambda u: sourcewatch.current_text(http_with({}), u),
        NOW,
    )
    assert [c.status for c in checks] == ["dead"]


def test_a_doi_quote_is_looked_up_in_the_open_copy(monkeypatch):
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    doi, copy = "https://doi.org/10.1/x", "https://j.org/full"
    article = (
        "<html><body><article>"
        + "".join(f"<p>{PAGE} Field number {i} was drained.</p>" for i in range(20))
        + "</article></body></html>"
    )
    work = {"id": "W1", "doi": doi, "locations": [{"pdf_url": copy, "landing_page_url": doi}]}
    http = http_with({f"https://api.openalex.org/works/{doi}": (200, json.dumps(work)), copy: (200, article)})
    files = [claims_file([("Farmers built bunds of mud", doi), ("Farmers dug canals with elephants", doi)])]
    checks = sourcewatch.check(files, lambda u: sourcewatch.current_text(http, u), NOW)
    assert [c.status for c in checks] == ["present", "gone"]


def test_wikipedia_footnote_numbers_do_not_count_but_other_numbers_do():
    url = "https://en.wikipedia.org/wiki/X"
    text = "The mountains rise steeply here.[3] The bund was built in 1975 by the state.[4]"
    old = r"The mountains rise steeply here.\[1\]: 162 The bund was built in 1975 by the state\[2"
    assert sourcewatch.find(old, url, text, 92).ok
    assert not sourcewatch.find(old.replace("1975", "1985"), url, text, 92).ok


def test_a_quote_in_a_caption_the_extractor_drops_is_still_present():
    article = "".join(f"<p>{PAGE} Field number {i} was drained.</p>" for i in range(20))
    page = (
        f"<html><body><article>{article}</article><footer>Over-riding plate bulges under strain</footer></body></html>"
    )
    http = http_with({"https://a.org/x": (200, page)})
    files = [claims_file([("Over-riding plate bulges under strain", "https://a.org/x")])]
    assert [c.status for c in sourcewatch.check(files, lambda u: sourcewatch.current_text(http, u), NOW)] == ["present"]


ARTICLE = "<article>" + "".join(f"<p>{PAGE} Field number {i} was drained.</p>" for i in range(20)) + "</article>"


def wayback_with(handler, now=0.0) -> archive.Archive:
    make = lambda: Http(transport=httpx.MockTransport(handler), sleep=lambda s: None)  # noqa: E731
    return archive.Archive(make, sleep=lambda s: None, clock=lambda: now)


def test_a_vanished_page_gets_the_newest_archived_copy_that_holds_the_quote(tmp_path):
    url = "https://gone.org/x"
    copy = f"https://web.archive.org/web/20200101000000/{url}"
    failures = iter([httpx.ConnectError("refused")])

    def handler(request):
        if error := next(failures, None):
            raise error
        address = str(request.url)
        if address.endswith(f"/web/2020/{url}"):
            return httpx.Response(302, headers={"location": copy})
        page = ARTICLE if address == copy else "parked domain"
        return httpx.Response(200, text=page, headers={"content-type": "text/html"})

    files = [claims_file([("Farmers built bunds of mud", url)])]
    checks = sourcewatch.check(files, lambda u: sourcewatch.Source(None), NOW)
    copies = sourcewatch.archived_copies(tmp_path, files, checks, NOW, wayback_with(handler))
    assert copies == {url: copy}
    gh = Gh()
    sourcewatch.report(checks, gh, copies)
    assert copy in next(c for c in gh.calls if c[:2] == ["issue", "create"])[-1]

    def refuse(request):
        raise httpx.ConnectError("refused")

    assert sourcewatch.archived_copies(tmp_path, files, checks, NOW, wayback_with(refuse)) == {url: copy}


def test_a_live_page_without_a_copy_is_saved(tmp_path):
    asked = []

    def handler(request):
        asked.append(str(request.url))
        return httpx.Response(404 if "/web/" in str(request.url) else 200, text="")

    files = [claims_file([("Farmers built bunds of mud", "https://a.org/x")])]
    checks = sourcewatch.check(files, lambda u: sourcewatch.Source(PAGE), NOW)
    assert sourcewatch.archived_copies(tmp_path, files, checks, NOW, wayback_with(handler)) == {}
    assert asked == ["https://web.archive.org/web/2026/https://a.org/x", "https://web.archive.org/save/https://a.org/x"]


def test_a_browser_check_page_is_blocked_not_dead():
    http = http_with({"https://a.org/x": (200, "<title>Checking your browser - reCAPTCHA</title>")})
    files = [claims_file([("Farmers built bunds of mud", "https://a.org/x")])]
    assert [c.status for c in sourcewatch.check(files, lambda u: sourcewatch.current_text(http, u), NOW)] == ["blocked"]
