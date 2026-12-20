import json
import math

import duckdb
import numpy as np

from atlas import config, embed
from atlas.http import Http

OSM_KEYS = [
    "natural",
    "waterway",
    "water",
    "landuse",
    "man_made",
    "historic",
    "amenity=place_of_worship",
    "amenity=marketplace",
    "leisure=park",
    "tourism=viewpoint",
    "bridge",
    "boundary=protected_area",
]
SHORTLIST = 300
PRE_SHORTLIST = 400


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


def candidates(con: duckdb.DuckDBPyConnection, season: config.Season) -> list[dict]:
    countries = sorted({c for s in season.systems for c in s.countries})
    excluded = set(season.excluded_kinds) | set(config.place_kinds().excluded)
    columns = {
        r[0]
        for r in con.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'mart_hotspots'"
        ).fetchall()
    }
    local = "local_wikis, local_titles" if "local_titles" in columns else "NULL AS local_wikis, NULL AS local_titles"
    rel = con.sql(
        f"""
        SELECT qid, country, label, enwiki_title, lat, lon, kind, base_score, half, systems, gap_wiki,
               has_wikivoyage, basin_id, main_basin_id, outlet_sea, endo, lang_gap, pageviews_pct, sitelinks_pct,
               lang_gap_pct, is_whs, sitelinks, en_views_60d, {local}
        FROM mart_hotspots
        WHERE country IN ({", ".join(f"'{c}'" for c in countries)}) AND enwiki_title IS NOT NULL
        """
    )
    rows = [dict(zip(rel.columns, r, strict=True)) for r in rel.fetchall()]
    rows = [r for r in rows if (r["kind"] or "other") not in excluded]
    prefix = f"{season.id}/"
    matched = [r for r in rows if any(s.startswith(prefix) for s in r["systems"] or [])]
    if matched:
        mlat = np.array([r["lat"] for r in matched], dtype=float)
        mlon = np.array([r["lon"] for r in matched], dtype=float)
    near_km = config.settings()["scoring"]["season"]["near_system_km"]
    for r in rows:
        systems = [s.removeprefix(prefix) for s in r["systems"] or [] if s.startswith(prefix)]
        r["system_id"] = systems[0] if systems else None
        distances = haversine_km(float(r["lat"]), float(r["lon"]), mlat, mlon) if matched and not systems else None
        if systems:
            r["season_fit"] = 1.0
        elif distances is not None and distances.min() <= near_km:
            r["season_fit"] = 0.5
            nearest = int(np.argmin(distances))
            r["system_id"] = matched[nearest]["systems"][0].removeprefix(prefix)
        else:
            r["season_fit"] = 0.0
    return [r for r in rows if r["season_fit"] > 0]


def wiki_lead(http: Http, site: str, title: str) -> tuple[str | None, str | None]:
    response = http.get(
        f"https://{site}/w/api.php",
        params={
            "action": "query",
            "prop": "extracts|pageimages",
            "exintro": "1",
            "explaintext": "1",
            "piprop": "name",
            "redirects": "1",
            "titles": title,
            "format": "json",
            "formatversion": "2",
        },
    )
    if response.status_code != 200:
        return None, None
    pages = response.json().get("query", {}).get("pages", [])
    if not pages or pages[0].get("missing"):
        return None, None
    return (pages[0].get("extract") or "")[:2500] or None, pages[0].get("pageimage")


def commons_license(http: Http, file_name: str) -> dict | None:
    response = http.get(
        "https://commons.wikimedia.org/w/api.php",
        params={
            "action": "query",
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
            "titles": f"File:{file_name}",
            "format": "json",
            "formatversion": "2",
        },
    )
    if response.status_code != 200:
        return None
    pages = response.json().get("query", {}).get("pages", [])
    info = (pages[0].get("imageinfo") or [None])[0] if pages else None
    if not info:
        return None
    meta = info.get("extmetadata", {})
    return {
        "file": file_name,
        "url": info.get("url"),
        "license": meta.get("LicenseShortName", {}).get("value"),
        "artist": meta.get("Artist", {}).get("value"),
        "source_url": info.get("descriptionurl"),
    }


def osm_feature_types(http: Http, lat: float, lon: float) -> int | None:
    parts = []
    for key in OSM_KEYS:
        k, _, v = key.partition("=")
        selector = f'["{k}"="{v}"]' if v else f'["{k}"]'
        parts.append(f"nwr{selector}(around:2000,{lat},{lon});")
    query = f"[out:json][timeout:25];({''.join(parts)});out tags 400;"
    try:
        response = http.post("https://overpass-api.de/api/interpreter", data={"data": query}, timeout_s=40)
    except Exception:
        return None
    if response.status_code != 200:
        return None
    types = set()
    for element in response.json().get("elements", []):
        tags = element.get("tags", {})
        for key in OSM_KEYS:
            k, _, v = key.partition("=")
            if k in tags and (not v or tags[k] == v):
                types.add(f"{k}={tags[k]}")
    return len(types)


def research_depth(http: Http, name: str, country: str) -> float:
    response = http.get("https://api.openalex.org/works", params={"search": f"{name} {country}", "per-page": "1"})
    if response.status_code != 200:
        return 0.0
    return math.log1p(response.json().get("meta", {}).get("count", 0))


def percent_ranks(values: list[float | None]) -> list[float]:
    known = sorted(v for v in values if v is not None)
    if len(known) < 2:
        return [0.5 for _ in values]
    return [(sum(k < v for k in known) / (len(known) - 1)) if v is not None else 0.0 for v in values]


def build(
    con: duckdb.DuckDBPyConnection,
    season_id: str,
    http: Http,
    *,
    client=None,
    overpass: bool = True,
    progress=None,
    included_only: bool = False,
) -> int:
    """Shortlist the season; places in its include list always make it. included_only adds just those."""
    season = config.season(season_id)
    include = set(season.include)
    weights = config.settings()["scoring"]["season"]
    countries = {c.iso2: c.name for c in config.scope().countries}
    rows = candidates(con, season)
    for r in rows:
        r["pre"] = weights["base_score"] * (r["base_score"] or 0) + weights["season_fit"] * r["season_fit"]
    rows = sorted(rows, key=lambda r: r["pre"], reverse=True)
    if included_only:
        rows = [r for r in rows if r["qid"] in include]
    else:
        rows = rows[:PRE_SHORTLIST] + [r for r in rows[PRE_SHORTLIST:] if r["qid"] in include]
    for n, r in enumerate(rows, 1):
        lead, image = wiki_lead(http, "en.wikipedia.org", r["enwiki_title"])
        r["enrichment"] = {"en_lead": lead, "image": commons_license(http, image) if image else None}
        if r.get("gap_wiki") and r["gap_wiki"] in (r["local_wikis"] or []):
            title = r["local_titles"][r["local_wikis"].index(r["gap_wiki"])]
            local, _ = wiki_lead(http, f"{r['gap_wiki']}.wikipedia.org", title)
            r["enrichment"].update({"local_wiki": r["gap_wiki"], "local_title": title, "local_lead": local})
        if r["has_wikivoyage"]:
            voy, _ = wiki_lead(http, "en.wikivoyage.org", r["enwiki_title"])
            r["enrichment"]["wikivoyage"] = voy
        r["visibility"] = osm_feature_types(http, r["lat"], r["lon"]) if overpass else None
        r["research_depth"] = research_depth(http, r["label"] or r["enwiki_title"], countries.get(r["country"], ""))
        if progress:
            progress(n, len(rows))
    texts = [(r["enrichment"]["en_lead"] or r["label"] or "")[:2000] for r in rows]
    vectors = embed.embed(con, [season.theme, *texts], step="season_embed", entity=season_id, client=client)
    matrix = np.asarray(vectors, dtype=np.float32)
    matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-12)
    cosines = matrix[1:] @ matrix[0]
    visibility = [0.5] * len(rows) if included_only else percent_ranks([r["visibility"] for r in rows])
    for r, cos, vis in zip(rows, cosines, visibility, strict=True):
        r["season_fit_total"] = min(1.0, r["season_fit"] + weights["theme_cosine"] * float(cos))
        r["visibility_pct"] = vis
        r["season_score"] = (
            weights["base_score"] * (r["base_score"] or 0)
            + weights["season_fit"] * r["season_fit_total"]
            + weights["visibility_pct"] * vis
        )
    rows = sorted(rows, key=lambda r: r["season_score"], reverse=True)
    if included_only:
        for r in rows:
            con.execute("DELETE FROM hotspot_season WHERE season_id = ? AND qid = ?", [season_id, r["qid"]])
    else:
        con.execute("DELETE FROM hotspot_season WHERE season_id = ?", [season_id])
    for rank, r in enumerate(rows):
        con.execute(
            """
            INSERT OR REPLACE INTO hotspots (qid, country, label, enwiki_title, lat, lon, kind, sitelinks,
                pageviews_12m, has_wikivoyage, is_whs, lang_gap, pageviews_pct, sitelinks_pct, lang_gap_pct,
                base_score, basin_id, main_basin_id, outlet_sea, half, endo, synced_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, now())
            """,
            [
                r["qid"],
                r["country"],
                r["label"],
                r["enwiki_title"],
                r["lat"],
                r["lon"],
                r["kind"],
                r["sitelinks"],
                (r["en_views_60d"] or 0) * 6,
                r["has_wikivoyage"],
                r["is_whs"],
                r["lang_gap"],
                r["pageviews_pct"],
                r["sitelinks_pct"],
                r["lang_gap_pct"],
                r["base_score"],
                r["basin_id"],
                r["main_basin_id"],
                r["outlet_sea"],
                r["half"],
                r["endo"],
            ],
        )
        con.execute(
            "INSERT INTO hotspot_season VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                r["qid"],
                season_id,
                r["system_id"],
                r["season_fit_total"],
                r["visibility_pct"],
                r["research_depth"],
                r["season_score"],
                rank < SHORTLIST or r["qid"] in include,
                json.dumps(r["enrichment"], ensure_ascii=False),
            ],
        )
    return sum(rank < SHORTLIST or r["qid"] in include for rank, r in enumerate(rows))
