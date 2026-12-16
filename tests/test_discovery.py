import json
from datetime import UTC, datetime
from urllib.parse import parse_qs

import duckdb
import httpx

from atlas import config, discovery
from atlas.http import Http


def binding(**values):
    return {k: {"value": v} for k, v in values.items()}


ITEMS = [
    binding(
        item="http://www.wikidata.org/entity/Q1",
        coord="POINT(80.39 8.34)",
        sl="20",
        lastrevid="5",
        label="Tissa Wewa",
        enwiki="https://en.wikipedia.org/wiki/Tissa_Wewa",
        whs="http://www.wikidata.org/entity/Q9259",
    ),
    binding(item="http://www.wikidata.org/entity/Q2", coord="Point(79.9 6.9)", sl="9", lastrevid="6", label="Colombo"),
]
P31 = [binding(item="http://www.wikidata.org/entity/Q1", p31="http://www.wikidata.org/entity/Q131681")]
LOCAL = [binding(item="http://www.wikidata.org/entity/Q1", wiki="https://si.wikipedia.org/", title="තිස්ස වැව")]


def fake(seen):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if "sparql" in request.url.path or "wikidata" in request.url.path:
            q = request.url.params["query"]
            rows = LOCAL if "VALUES ?wiki" in q else P31 if "?p31 WHERE" in q else ITEMS
            return httpx.Response(200, json={"results": {"bindings": rows}})
        form = parse_qs(request.content.decode())
        titles = form["titles"][0].split("|")
        pages = [
            {
                "title": t.replace("_", " "),
                "length": 5000 if request.url.host.startswith("en") else 9000,
                **(
                    {"pageviews": {"2026-12-01": 10, "2026-12-02": None, "2026-12-03": 5}}
                    if "pageviews" in form["prop"][0]
                    else {}
                ),
            }
            for t in titles
        ]
        return httpx.Response(200, json={"query": {"pages": pages}})

    return Http(transport=httpx.MockTransport(handler), sleep=lambda s: None)


def test_a_country_run_writes_one_row_per_item_with_lengths_and_views(tmp_path):
    seen = []
    path, count = discovery.run_country(fake(seen), "LK", tmp_path, datetime(2026, 12, 16, tzinfo=UTC))
    assert count == 2
    rows = duckdb.sql(
        f"SELECT qid, lat, lon, is_whs, p31, enwiki_title, en_len, en_views_60d, local_wikis, local_lens "
        f"FROM read_parquet('{path}') ORDER BY qid"
    ).fetchall()
    assert rows[0] == ("Q1", 8.34, 80.39, True, ["Q131681"], "Tissa Wewa", 5000, 15, ["si"], [9000])
    assert rows[1][3] is False and rows[1][5] is None
    posts = [r for r in seen if r.method == "POST"]
    assert {r.url.host for r in posts} == {"en.wikipedia.org", "si.wikipedia.org"}


def test_place_kinds_take_the_first_matching_kind():
    kinds = config.PlaceKinds(
        excluded=["infrastructure"], kinds={"water_body": ["Q23397"], "infrastructure": ["Q1248784"]}
    )
    assert kinds.kind_of(["Q1248784", "Q23397"]) == "water_body"
    assert kinds.kind_of(["Q5"]) == "other"
    assert json.dumps(kinds.excluded) == '["infrastructure"]'
