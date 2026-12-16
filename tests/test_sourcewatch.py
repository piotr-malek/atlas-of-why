import json
from datetime import UTC, datetime

import duckdb

from atlas import sourcewatch
from atlas.contracts.claims import ClaimsFile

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
        return PAGE if url == "https://a.org/page" else None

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
        [claims_file([("Kuttanad lies 1.2 to 3.0 metres below sea level", "https://a.org/page")])], lambda u: PAGE, NOW
    )
    gh = Gh([{"number": 7, "title": "Re-verify: kuttanad"}])
    assert sourcewatch.report(checks, gh) == {"kuttanad": None}
    assert ["issue", "close", "7", "--comment", "Every cited quote is present again."] in gh.calls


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
