# /// script
# requires-python = ">=3.13"
# dependencies = ["httpx"]
# ///
import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from points import UA

WDQS = "https://query.wikidata.org/sparql"
QLEVER = "https://qlever.cs.uni-freiburg.de/api/wikidata"

INDIA_ALL = """
SELECT ?item ?coord ?sl WHERE {
  ?item wdt:P17 wd:Q668 ; wdt:P625 ?coord ; wikibase:sitelinks ?sl .
  FILTER(?sl >= 8)
}"""

INDIA_BOX = """
SELECT ?item ?coord ?sl WHERE {
  SERVICE wikibase:box {
    ?item wdt:P625 ?coord .
    bd:serviceParam wikibase:cornerSouthWest "Point(%s %s)"^^geo:wktLiteral .
    bd:serviceParam wikibase:cornerNorthEast "Point(%s %s)"^^geo:wktLiteral .
  }
  ?item wdt:P17 wd:Q668 ; wikibase:sitelinks ?sl .
  FILTER(?sl >= 8)
}"""

QLEVER_INDIA = """
PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX wikibase: <http://wikiba.se/ontology#>
SELECT ?item ?coord ?sl WHERE {
  ?item wdt:P17 wd:Q668 ; wdt:P625 ?coord .
  ?item ^<http://schema.org/about> ?article .
  ?item wikibase:sitelinks ?sl .
  FILTER(?sl >= 8)
}"""


def sparql(client: httpx.Client, url: str, query: str) -> dict:
    t0 = time.time()
    try:
        r = client.get(url, params={"query": query}, headers={"Accept": "application/sparql-results+json"}, timeout=90)
        rows = len(r.json()["results"]["bindings"]) if r.status_code == 200 else None
        return {"status": r.status_code, "rows": rows, "seconds": round(time.time() - t0, 1)}
    except Exception as e:
        return {"error": type(e).__name__, "detail": str(e)[:200], "seconds": round(time.time() - t0, 1)}


def main() -> None:
    client = httpx.Client(headers={"User-Agent": UA})
    out = {}
    out["mediawiki"] = client.get("https://en.wikipedia.org/w/api.php", params={"action": "query", "titles": "East Kolkata Wetlands|Kuttanad", "prop": "info", "format": "json"}).status_code
    out["mediawiki_ml"] = client.get("https://ml.wikipedia.org/w/api.php", params={"action": "query", "titles": "കുട്ടനാട്", "prop": "info", "format": "json"}).status_code
    out["pageviews"] = client.get("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/Kuttanad/monthly/2025120100/2026113000").status_code
    out["wdqs_india_all"] = sparql(client, WDQS, INDIA_ALL)
    boxes = []
    for lon0 in range(68, 98, 6):
        for lat0 in range(6, 38, 8):
            boxes.append(sparql(client, WDQS, INDIA_BOX % (lon0, lat0, lon0 + 6, lat0 + 8)))
    out["wdqs_india_boxes"] = {"boxes": len(boxes), "ok": sum(b.get("status") == 200 for b in boxes), "rows": sum(b.get("rows") or 0 for b in boxes), "max_seconds": max(b["seconds"] for b in boxes), "failures": [b for b in boxes if b.get("status") != 200]}
    out["qlever_india_all"] = sparql(client, QLEVER, QLEVER_INDIA)
    print(json.dumps(out, indent=2))
    (Path(__file__).parent / "results" / "a07_a08.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
