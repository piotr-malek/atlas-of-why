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

FULL = """
SELECT ?item ?coord ?sl ?p31 ?enwiki ?lastrevid WHERE {
  ?item wdt:P17 wd:Q668 ; wdt:P625 ?coord ; wikibase:sitelinks ?sl ; schema:version ?lastrevid .
  FILTER(?sl >= 8)
  OPTIONAL { ?item wdt:P31 ?p31 }
  OPTIONAL { ?enwiki schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> }
}"""
QLEVER_FULL = """
PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX schema: <http://schema.org/>
""" + FULL

client = httpx.Client(headers={"User-Agent": UA, "Accept": "application/sparql-results+json"}, follow_redirects=True, timeout=120)
out = {}
for name, url, q in [("wdqs_full", "https://query.wikidata.org/sparql", FULL), ("qlever_full", "https://qlever.cs.uni-freiburg.de/api/wikidata", QLEVER_FULL)]:
    t0 = time.time()
    r = client.get(url, params={"query": q})
    rows = r.json()["results"]["bindings"] if r.status_code == 200 else []
    out[name] = {"status": r.status_code, "final_url": str(r.url).split("?")[0], "rows": len(rows), "distinct_items": len({b["item"]["value"] for b in rows}), "seconds": round(time.time() - t0, 1), "error": r.text[:300] if r.status_code != 200 else None}
print(json.dumps(out, indent=2))
(Path(__file__).parent / "results" / "a08b.json").write_text(json.dumps(out, indent=2))
