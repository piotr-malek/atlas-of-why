import json
from urllib.parse import quote

import httpx
import pytest
from pydantic import ValidationError

from atlas import config, dig, gather, llm, openalex, webtext, wiki
from atlas.http import Http

FILLER = "The delta's polders sit below the level of the lake and are drained by pumps each season. " * 12
PAGE = "<html><head><title>{title}</title></head><body><article><h1>{title}</h1><p>{body}</p></article></body></html>"


def html(title: str, body: str = FILLER) -> httpx.Response:
    return httpx.Response(200, headers={"content-type": "text/html"}, text=PAGE.format(title=title, body=body))


ENTITIES = {
    "Q1": {
        "claims": {"P206": [{"mainsnak": {"datavalue": {"value": {"id": "Q2"}}}}]},
        "sitelinks": {
            "enwiki": {"title": "Kuttanad"},
            "mlwiki": {"title": "കുട്ടനാട്"},
            "enwikivoyage": {"title": "Kuttanad"},
            "commonswiki": {"title": "Category:Kuttanad"},
        },
        "labels": {"en": {"value": "Kuttanad"}},
    },
    "Q2": {"claims": {}, "sitelinks": {"enwiki": {"title": "Vembanad"}}, "labels": {"en": {"value": "Vembanad"}}},
}
ARTICLES = {
    ("en.wikipedia.org", "Kuttanad"): (101, "Kuttanad is a delta region.\n== Geography ==\n" + FILLER),
    ("ml.wikipedia.org", "കുട്ടനാട്"): (102, "കുട്ടനാട് " + FILLER),
    ("en.wikipedia.org", "Vembanad"): (103, "Vembanad is a lake.\n" + FILLER),
    ("en.wikipedia.org", "Kari land"): (104, "Kari soils are acid.\n" + FILLER),
    ("en.wikivoyage.org", "Kuttanad"): (105, "Understand\n" + FILLER),
    ("en.wikipedia.org", "Coir"): (109, "Coir is a fibre.\n" + FILLER),
    ("en.wikipedia.org", "Thottappally Spillway"): (110, "The spillway drains floods.\n" + FILLER),
}
MAIN_LINKS = ["Coir", "Thottappally Spillway", "Kuttanad"]
DESCRIPTIONS: dict[str, str] = {}
POSTS: dict[str, list[dict]] = {}
LINKS = [
    "https://geohack.toolforge.org/geohack.php?pagename=Kuttanad",
    "https://press.example.com/story",
    "https://web.archive.org/web/2019/https://dead.gov.in/report.html",
    "https://dead.gov.in/report.html",
    "https://blocked.ac.in/paper",
    "https://books.google.com/books?id=x",
]
WORK = {
    "id": "https://openalex.org/W1",
    "doi": "https://doi.org/10.1/x",
    "display_name": "Below sea level farming in Kuttanad",
    "publication_year": 2020,
    "language": "en",
    "abstract_inverted_index": {"Farming": [0], "below": [1], "sea": [2], "level.": [3]},
    "best_oa_location": {"landing_page_url": "https://journal.example.org/w1", "pdf_url": None, "license": "cc-by"},
}


def web(seen: list[httpx.Request]):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        host, params = request.url.host, dict(request.url.params)
        if request.url.path == "/robots.txt":
            body = "User-agent: *\nDisallow: /" if host == "blocked.ac.in" else "User-agent: *\nAllow: /"
            return httpx.Response(200, headers={"content-type": "text/plain"}, text=body)
        if request.url.path == "/wp-json/wp/v2/posts":
            return httpx.Response(200, json=POSTS.get(host, []))
        if host == "www.wikidata.org":
            ids = params["ids"].split("|")
            return httpx.Response(200, json={"entities": {i: ENTITIES.get(i, {"missing": ""}) for i in ids}})
        if host.endswith(("wikipedia.org", "wikivoyage.org")):
            if params["action"] == "parse":
                links = {"101": LINKS, "106": ["https://admin.example.gov.in/whos-who"]}.get(params["oldid"], [])
                return httpx.Response(200, json={"parse": {"externallinks": links}})
            title = params["titles"]
            if params.get("prop") == "links":
                found = [{"title": t} for t in MAIN_LINKS] if (host, title) == ("en.wikipedia.org", "Kuttanad") else []
                return httpx.Response(200, json={"query": {"pages": [{"title": title, "links": found}]}})
            if params.get("prop") == "description|pageprops":
                pages = [
                    {"title": t, "pageprops": {"disambiguation": ""}}
                    if t == "Delta"
                    else {"title": t, "description": DESCRIPTIONS.get(t, f"about {t.lower()}")}
                    if (host, t) in ARTICLES
                    else {"title": t, "missing": True}
                    for t in title.split("|")
                ]
                return httpx.Response(200, json={"query": {"pages": pages}})
            if params.get("prop") == "info":
                length = len(ARTICLES[(host, title)][1].encode()) if (host, title) in ARTICLES else 0
                return httpx.Response(200, json={"query": {"pages": [{"title": title, "length": length}]}})
            if title == "Delta":
                page = {"title": title, "pageprops": {"disambiguation": ""}}
                return httpx.Response(200, json={"query": {"pages": [page]}})
            if (host, title) not in ARTICLES:
                return httpx.Response(200, json={"query": {"pages": [{"title": title, "missing": True}]}})
            revid, text = ARTICLES[(host, title)]
            page = {"title": title, "extract": text, "revisions": [{"revid": revid}]}
            return httpx.Response(200, json={"query": {"pages": [page]}})
        if host == "api.openalex.org":
            return httpx.Response(200, json={"results": [WORK]})
        if host == "archive.org":
            return httpx.Response(200, text=("x" * 5000) + " Kuttanad is low-lying rice land. " + ("y" * 5000))
        if host == "web.archive.org":
            return html("Archived report")
        if host == "dead.gov.in":
            return httpx.Response(404)
        if host in ("press.example.com", "admin.example.gov.in", "india.mongabay.com"):
            return html("Press story")
        if host == "journal.example.org":
            return html("Full paper")
        return httpx.Response(404)

    return handler


@pytest.fixture
def question(con, monkeypatch):
    con.execute("INSERT INTO hotspots (qid, country, label, lat, lon) VALUES ('Q1', 'IN', 'Kuttanad', 9.4, 76.4)")
    con.execute(
        "INSERT INTO questions (id, qid, season_id, text, hook, forces, embedded_assumptions) VALUES "
        "('q1', 'Q1', 's01', 'Why do farmers here grow rice below sea level?', 'Fields lower than the lake', "
        "['reclamation'], '[\"the fields are below sea level\"]')"
    )
    brief = config.Brief(
        id="kerala",
        title="Kerala backwaters",
        countries=["IN"],
        leads=["Look at the Thottappally spillway."],
        gazetteers=[config.Gazetteer(archive_id="travancore1906", title="Travancore State Manual", year=1906)],
    )
    monkeypatch.setattr(config, "briefs", lambda: [brief])
    return dig.load(con, "q1")


def fake_ollama(content: dict, seen: list[dict]) -> llm.Ollama:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        if request.url.path == "/api/embed":
            return httpx.Response(
                200, json={"embeddings": [[0.0, 1.0] if "coir" in t else [1.0, 0.0] for t in body["input"]]}
            )
        return httpx.Response(200, json={"message": {"content": json.dumps(content)}})

    return llm.Ollama(transport=httpx.MockTransport(handler))


def local(con, question, http) -> list[gather.Doc]:
    return gather.local(
        con,
        question,
        http,
        titles=["Kari land", "Made up article", "Delta"],
        queries=["Kuttanad reclamation", "Vembanad salinity barrier"],
        asks=["How was the land reclaimed?", "Why is the soil acid?"],
        client=fake_ollama({}, []),
    )


def test_load_reads_question_and_hotspot(question):
    assert question.place == "Kuttanad"
    assert question.country == "IN"
    assert question.assumptions == ["the fields are below sea level"]


def test_reference_urls_pair_wayback_copies_and_skip_tool_links():
    assert wiki.reference_urls(LINKS) == [
        ("https://press.example.com/story", None),
        ("https://dead.gov.in/report.html", "https://web.archive.org/web/2019/https://dead.gov.in/report.html"),
        ("https://blocked.ac.in/paper", None),
    ]


def test_site_of_maps_sitelink_keys():
    assert wiki.site_of("enwiki") == "en.wikipedia.org"
    assert wiki.site_of("enwikivoyage") == "en.wikivoyage.org"
    assert wiki.site_of("commonswiki") is None


def test_openalex_rebuilds_abstract_and_reads_license():
    work = openalex.parse(WORK)
    assert work.abstract == "Farming below sea level."
    assert work.open_license and work.url == "https://doi.org/10.1/x"


def test_openalex_key_never_reaches_the_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "secret-key-123")
    seen: list[httpx.Request] = []
    http = Http(cache_dir=tmp_path, transport=httpx.MockTransport(web(seen)), sleep=lambda s: None)
    openalex.search(http, "Kuttanad", 3)
    assert seen[0].url.params["api_key"] == "secret-key-123"
    cached = [p.read_text() for p in tmp_path.rglob("*.json")]
    assert cached and not any("secret-key-123" in text for text in cached)


def test_robots_disallow_is_respected():
    http = Http(transport=httpx.MockTransport(web([])), sleep=lambda s: None)
    assert not webtext.robots_ok(http, "https://blocked.ac.in/paper")
    assert webtext.robots_ok(http, "https://press.example.com/story")


def test_fetch_rejects_short_non_html_and_unreachable_pages():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "gone.example":
            raise httpx.ConnectError("nodename nor servname provided")
        if request.url.path == "/short":
            return html("Short", "Too short.")
        return httpx.Response(200, headers={"content-type": "application/zip"}, content=b"PK")

    http = Http(transport=httpx.MockTransport(handler), sleep=lambda s: None)
    assert webtext.fetch(http, "https://a.org/short") is None
    assert webtext.fetch(http, "https://a.org/file.zip") is None
    assert webtext.fetch(http, "https://gone.example/page") is None


def test_gather_follows_graph_references_openalex_and_gazetteer(con, question, monkeypatch):
    seen: list[httpx.Request] = []
    http = Http(transport=httpx.MockTransport(web(seen)), sleep=lambda s: None)
    docs = local(con, question, http)
    assert len(docs) == 11
    by_url = {d.url: (d.url, d.family, d.oldid, d.license, d.wayback_url, d.text) for d in docs}
    wiki_titles = {d.url.split("title=")[1].split("&")[0] for d in docs if "title=" in d.url}
    assert wiki_titles == {"Kuttanad", quote("കുട്ടനാട്"), "Vembanad", "Kari_land", "Coir", "Thottappally_Spillway"}
    assert by_url["https://dead.gov.in/report.html"][1:5] == (
        "official",
        None,
        None,
        "https://web.archive.org/web/2019/https://dead.gov.in/report.html",
    )
    assert "https://blocked.ac.in/paper" not in by_url
    assert not any(r.url.host == "blocked.ac.in" and r.url.path != "/robots.txt" for r in seen)
    assert by_url["https://doi.org/10.1/x"][1] == "scholarly"
    assert by_url["https://archive.org/details/travancore1906"][3] == "Public domain"
    text = by_url["https://doi.org/10.1/x"][5]
    assert "Farming below sea level." in text and "polders" in text


def test_gather_respects_the_source_cap(con, question, monkeypatch):
    settings = config.settings()
    monkeypatch.setitem(settings, "gather", {**settings["gather"], "max_sources": 3})
    http = Http(transport=httpx.MockTransport(web([])), sleep=lambda s: None)
    assert len(local(con, question, http)) == 3


def test_windows_keep_text_around_mentions():
    text = "a" * 100 + " Kuttanad " + "b" * 100 + " kuttanad " + "c" * 500
    out = gather.windows(text, ["Kuttanad"], 40)
    assert out.count("[…]") == 1 and len(out) < 120


def test_brief_rejects_gazetteers_still_in_copyright():
    with pytest.raises(ValidationError):
        config.Gazetteer(archive_id="x", title="Modern atlas", year=1950)


def test_gather_takes_the_two_longest_local_articles(con, question, monkeypatch):
    sitelinks = {**ENTITIES["Q1"]["sitelinks"], "tawiki": {"title": "குட்டநாடு"}, "tewiki": {"title": "కుట్టనాడు"}}
    monkeypatch.setitem(ENTITIES, "Q1", {**ENTITIES["Q1"], "sitelinks": sitelinks})
    monkeypatch.setitem(ARTICLES, ("ta.wikipedia.org", "குட்டநாடு"), (107, "குட்டநாடு " + FILLER[:700]))
    monkeypatch.setitem(ARTICLES, ("te.wikipedia.org", "కుట్టనాడు"), (108, "కుట్టనాడు " + FILLER + FILLER))
    http = Http(transport=httpx.MockTransport(web([])), sleep=lambda s: None)
    hosts = {d.url.split("/")[2] for d in local(con, question, http) if "wikipedia" in d.url}
    assert hosts == {"en.wikipedia.org", "ml.wikipedia.org", "te.wikipedia.org"}


def test_gather_reads_admin_area_articles_but_not_their_references(con, question, monkeypatch):
    claims = {**ENTITIES["Q1"]["claims"], "P131": [{"mainsnak": {"datavalue": {"value": {"id": "Q3"}}}}]}
    monkeypatch.setitem(ENTITIES, "Q1", {**ENTITIES["Q1"], "claims": claims})
    monkeypatch.setitem(ENTITIES, "Q3", {"claims": {}, "sitelinks": {"enwiki": {"title": "Alappuzha district"}}})
    monkeypatch.setitem(ARTICLES, ("en.wikipedia.org", "Alappuzha district"), (106, "A district.\n" + FILLER))
    http = Http(transport=httpx.MockTransport(web([])), sleep=lambda s: None)
    urls = [d.url for d in local(con, question, http)]
    assert any("Alappuzha_district" in u for u in urls)
    assert "https://admin.example.gov.in/whos-who" not in urls
    assert "https://press.example.com/story" in urls


def test_gather_reads_expansion_titles_before_admin_area_articles(con, question, monkeypatch):
    claims = {**ENTITIES["Q1"]["claims"], "P131": [{"mainsnak": {"datavalue": {"value": {"id": "Q3"}}}}]}
    monkeypatch.setitem(ENTITIES, "Q1", {**ENTITIES["Q1"], "claims": claims})
    monkeypatch.setitem(ENTITIES, "Q3", {"claims": {}, "sitelinks": {"enwiki": {"title": "Alappuzha district"}}})
    monkeypatch.setitem(ARTICLES, ("en.wikipedia.org", "Alappuzha district"), (106, "A district.\n" + FILLER))
    http = Http(transport=httpx.MockTransport(web([])), sleep=lambda s: None)
    titles = [d.title for d in local(con, question, http) if d.family == "wikipedia"]
    assert titles.index("Kari land") < titles.index("Alappuzha district")


def test_gather_ranks_linked_articles_by_relevance(con, question):
    http = Http(transport=httpx.MockTransport(web([])), sleep=lambda s: None)
    titles = [d.title for d in local(con, question, http) if d.family == "wikipedia"]
    assert titles[0] == "Kuttanad" and titles.count("Kuttanad") == 1
    assert titles.index("Thottappally Spillway") < titles.index("Coir")


def test_gather_reads_articles_about_the_country_first(con, question, monkeypatch):
    monkeypatch.setitem(DESCRIPTIONS, "Coir", "coir fibre made in India")
    http = Http(transport=httpx.MockTransport(web([])), sleep=lambda s: None)
    titles = [d.title for d in local(con, question, http) if d.family == "wikipedia"]
    assert titles.index("Coir") < titles.index("Thottappally Spillway")


def test_gather_reads_press_stories_found_by_wordpress_search_when_relevant(con, question, monkeypatch):
    post = {"title": {"rendered": "Why Kuttanad&#8217;s farmers leave"}, "excerpt": {"rendered": "<p>Floods</p>"}}
    monkeypatch.setitem(
        POSTS,
        "india.mongabay.com",
        [
            {**post, "link": "https://india.mongabay.com/2021/08/kuttanad"},
            {**post, "link": "https://india.mongabay.com/2024/coir", "title": {"rendered": "A coir market"}},
        ],
    )
    seen: list[httpx.Request] = []
    http = Http(transport=httpx.MockTransport(web(seen)), sleep=lambda s: None)
    urls = {d.url: d.family for d in local(con, question, http)}
    assert urls["https://india.mongabay.com/2021/08/kuttanad"] == "press"
    assert "https://india.mongabay.com/2024/coir" not in urls
    searches = [r for r in seen if r.url.path == "/wp-json/wp/v2/posts"]
    assert {r.url.host for r in searches} == {"news.mongabay.com", "india.mongabay.com"}
    assert searches[0].url.params["orderby"] == "relevance"


def test_spare_slots_go_round_the_kinds(con, question, monkeypatch):
    settings = config.settings()
    budget = {kind: 0 for kind in gather.KINDS}
    monkeypatch.setitem(settings, "gather", {**settings["gather"], "budget": budget, "max_sources": 4})
    http = Http(transport=httpx.MockTransport(web([])), sleep=lambda s: None)
    assert [d.family for d in local(con, question, http)] == ["wikipedia", "travel", "official", "scholarly"]
