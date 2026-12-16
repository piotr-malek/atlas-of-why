import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import duckdb
import httpx

from atlas import config
from atlas.contracts.hotspots import PARQUET_COLUMNS, country_file
from atlas.http import Http

PREFIXES = """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX schema: <http://schema.org/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX p: <http://www.wikidata.org/prop/>
PREFIX ps: <http://www.wikidata.org/prop/statement/>
"""
MIN_SITELINKS = 8
WHS = "Q9259"
BATCH = 50

ITEMS = """SELECT ?item ?coord ?sl ?lastrevid ?label ?enwiki ?voy ?whs WHERE {
  ?item wdt:P17 wd:%(qid)s ; wdt:P625 ?coord ; wikibase:sitelinks ?sl ; schema:version ?lastrevid .
  FILTER(?sl >= %(min)d)
  OPTIONAL { ?item rdfs:label ?label . FILTER(LANG(?label) = "en") }
  OPTIONAL { ?enwiki schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> }
  OPTIONAL { ?voy schema:about ?item ; schema:isPartOf <https://en.wikivoyage.org/> }
  OPTIONAL { ?item wdt:P1435 ?whs . FILTER(?whs = wd:Q9259) }
}"""
P31 = """SELECT ?item ?p31 WHERE {
  ?item wdt:P17 wd:%(qid)s ; wdt:P625 ?coord ; wikibase:sitelinks ?sl ; wdt:P31 ?p31 .
  FILTER(?sl >= %(min)d)
}"""
LOCAL = """SELECT ?item ?wiki ?title WHERE {
  VALUES ?wiki { %(wikis)s }
  ?item wdt:P17 wd:%(qid)s ; wdt:P625 ?coord ; wikibase:sitelinks ?sl .
  FILTER(?sl >= %(min)d)
  ?article schema:about ?item ; schema:isPartOf ?wiki ; schema:name ?title .
}"""


@dataclass
class Hotspot:
    qid: str
    country: str
    label: str | None
    lat: float
    lon: float
    sitelinks: int
    lastrevid: int
    enwiki_title: str | None
    has_wikivoyage: bool
    is_whs: bool
    p31: list[str] = field(default_factory=list)
    local: dict[str, str] = field(default_factory=dict)
    local_lens: dict[str, int] = field(default_factory=dict)
    en_len: int | None = None
    en_views_60d: int | None = None


def sparql(http: Http, query: str) -> list[dict]:
    settings = config.settings()["sparql"]
    last_error: Exception | None = None
    for url in (settings["primary"], settings["fallback"]):
        for attempt in range(4):
            try:
                response = http.get(
                    url,
                    params={"query": PREFIXES + query},
                    headers={"Accept": "application/sparql-results+json"},
                    cache=False,
                    timeout_s=300,
                )
            except httpx.HTTPError as error:
                last_error = error
                break
            if response.status_code == 200:
                return response.json()["results"]["bindings"]
            last_error = RuntimeError(f"{url}: HTTP {response.status_code} {response.text[:200]}")
            if response.status_code != 429:
                break
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"SPARQL failed on both endpoints: {last_error}")


def _qid(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def _point(wkt: str) -> tuple[float, float]:
    lon, lat = wkt[wkt.index("(") + 1 :].rstrip(")").split()[:2]
    return float(lat), float(lon)


def _title(article_uri: str) -> str:
    from urllib.parse import unquote

    return unquote(article_uri.rsplit("/wiki/", 1)[-1]).replace("_", " ")


def query_country(http: Http, country: config.Country) -> dict[str, Hotspot]:
    args = {"qid": country.qid, "min": MIN_SITELINKS}
    spots: dict[str, Hotspot] = {}
    for row in sparql(http, ITEMS % args):
        qid = _qid(row["item"]["value"])
        try:
            lat, lon = _point(row["coord"]["value"])
        except ValueError:
            continue
        spot = spots.get(qid)
        if spot is None:
            spots[qid] = Hotspot(
                qid=qid,
                country=country.iso2,
                label=row.get("label", {}).get("value"),
                lat=lat,
                lon=lon,
                sitelinks=int(row["sl"]["value"]),
                lastrevid=int(row["lastrevid"]["value"]),
                enwiki_title=_title(row["enwiki"]["value"]) if "enwiki" in row else None,
                has_wikivoyage="voy" in row,
                is_whs="whs" in row,
            )
        else:
            spot.is_whs |= "whs" in row
            spot.has_wikivoyage |= "voy" in row
    for row in sparql(http, P31 % args):
        spot = spots.get(_qid(row["item"]["value"]))
        if spot and (p31 := _qid(row["p31"]["value"])) not in spot.p31:
            spot.p31.append(p31)
    wikis = [w for w in country.wikis if w not in config.scope().bot_wikis]
    if wikis:
        values = " ".join(f"<https://{w}.wikipedia.org/>" for w in wikis)
        for row in sparql(http, LOCAL % {**args, "wikis": values}):
            spot = spots.get(_qid(row["item"]["value"]))
            if spot:
                wiki = row["wiki"]["value"].removeprefix("https://").split(".")[0]
                spot.local[wiki] = row["title"]["value"]
    return spots


def page_info(http: Http, site: str, titles: list[str], views: bool) -> dict[str, tuple[int | None, int | None]]:
    """Length in bytes (and the last 60 days of pageviews) per title, 50 titles per call."""
    out: dict[str, tuple[int | None, int | None]] = {}
    for i in range(0, len(titles), BATCH):
        batch = titles[i : i + BATCH]
        params = {
            "action": "query",
            "prop": "info|pageviews" if views else "info",
            "titles": "|".join(batch),
            "redirects": "1",
            "format": "json",
            "formatversion": "2",
        }
        if views:
            params["pvipdays"] = "60"
        pages: dict[str, dict] = {}
        normal: dict[str, str] = {}
        while True:
            response = http.post(f"https://{site}/w/api.php", data=params, cache=False)
            if response.status_code != 200:
                raise RuntimeError(f"{site} api.php: HTTP {response.status_code}")
            body = response.json()
            query = body.get("query", {})
            for item in query.get("normalized", []) + query.get("redirects", []):
                normal[item["from"]] = item["to"]
            for page in query.get("pages", []):
                merged = pages.setdefault(page["title"], {})
                merged.update({k: v for k, v in page.items() if k != "pageviews"})
                if "pageviews" in page:
                    merged.setdefault("pageviews", {}).update(page["pageviews"])
            if "continue" not in body:
                break
            params = {**params, **body["continue"]}
        for title in batch:
            resolved = title
            for _ in range(3):
                resolved = normal.get(resolved, resolved)
            page = pages.get(resolved, {})
            if page.get("missing"):
                continue
            daily = page.get("pageviews") or {}
            out[title] = (page.get("length"), sum(v or 0 for v in daily.values()) if views else None)
    return out


def enrich(http: Http, spots: dict[str, Hotspot]) -> None:
    en = [s.enwiki_title for s in spots.values() if s.enwiki_title]
    info = page_info(http, "en.wikipedia.org", en, views=True)
    for s in spots.values():
        if s.enwiki_title in info:
            s.en_len, s.en_views_60d = info[s.enwiki_title]
    wikis = sorted({w for s in spots.values() for w in s.local})
    for wiki in wikis:
        titles = [s.local[wiki] for s in spots.values() if wiki in s.local]
        lengths = page_info(http, f"{wiki}.wikipedia.org", titles, views=False)
        for s in spots.values():
            if wiki in s.local and s.local[wiki] in lengths and lengths[s.local[wiki]][0] is not None:
                s.local_lens[wiki] = lengths[s.local[wiki]][0]


def write(spots: dict[str, Hotspot], path: Path, fetched_at: datetime) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.execute(f"CREATE TABLE t ({', '.join(f'{n} {k}' for n, k in PARQUET_COLUMNS.items())})")
    rows = []
    for s in sorted(spots.values(), key=lambda s: s.qid):
        wikis = sorted(w for w in s.local if w in s.local_lens)
        rows.append(
            (
                s.qid,
                s.country,
                s.label,
                s.lat,
                s.lon,
                s.sitelinks,
                s.p31,
                s.is_whs,
                s.has_wikivoyage,
                s.enwiki_title,
                s.en_len,
                s.en_views_60d,
                wikis,
                [s.local[w] for w in wikis],
                [s.local_lens[w] for w in wikis],
                s.lastrevid,
                fetched_at,
            )
        )
    if rows:
        con.executemany(f"INSERT INTO t VALUES ({', '.join('?' for _ in PARQUET_COLUMNS)})", rows)
    tmp = path.with_name(path.name + ".tmp")
    con.execute(f"COPY (SELECT * FROM t ORDER BY qid) TO '{tmp}' (FORMAT parquet)")
    con.close()
    tmp.replace(path)


def run_country(http: Http, iso2: str, root: Path, fetched_at: datetime) -> tuple[Path, int]:
    country = next(c for c in config.scope().countries if c.iso2 == iso2)
    spots = query_country(http, country)
    enrich(http, spots)
    path = country_file(root, iso2)
    write(spots, path, fetched_at)
    return path, len(spots)
