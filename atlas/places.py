import math
import re
from pathlib import Path

import duckdb
import yaml
from pydantic import BaseModel

from atlas import config, dig, entries, lint, llm, wiki
from atlas.http import Http
from atlas.workbench import workbench

NOMINATIM = "https://nominatim.openstreetmap.org/search"


class Named(BaseModel):
    name: str
    kind: str


class NamedList(BaseModel):
    places: list[Named]


class Place(BaseModel):
    name: str
    kind: str
    lat: float
    lon: float
    source: str


def path(slug: str) -> Path:
    return workbench() / "places" / f"{slug}.yaml"


def km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    dy = (lat2 - lat1) * 111.32
    dx = (lon2 - lon1) * 111.32 * math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot(dx, dy)


def story_text(text: str) -> str:
    front, body = lint.split_entry(text)
    body = body.split("## Questions readers ask")[0]
    return lint.MARKER.sub("", "\n".join([body, *front.get("notice", [])])).strip()


def in_text(names: list[Named], text: str, place: str) -> list[Named]:
    seen: set[str] = set()
    out = []
    for n in names:
        name = n.name.strip().removeprefix("the ").strip()
        if name and name in text and name.lower() != place.lower() and name.lower() not in seen:
            seen.add(name.lower())
            out.append(Named(name=name, kind=n.kind))
    return out


def by_suffix(text: str, suffixes: list[str]) -> list[Named]:
    pattern = re.compile(r"\b((?:[A-Z][\w'’-]+ )+(?:" + "|".join(map(re.escape, suffixes)) + r"))\b")
    return [Named(name=re.sub(r"^The ", "", m.group(1)), kind="other") for m in pattern.finditer(text)]


def coords(entity: dict) -> tuple[float, float] | None:
    for claim in entity.get("claims", {}).get("P625", []):
        value = claim.get("mainsnak", {}).get("datavalue", {}).get("value")
        if isinstance(value, dict) and "latitude" in value:
            return value["latitude"], value["longitude"]
    return None


def search(http: Http, name: str, tries: int = 4) -> list[str]:
    for attempt in range(tries):
        response = http.get(
            wiki.WIKIDATA,
            params={"action": "wbsearchentities", "search": name, "language": "en", "limit": 7, "format": "json"},
            cache=False,
        )
        response.raise_for_status()
        error = response.json().get("error")
        if not error:
            return [hit["id"] for hit in response.json().get("search", [])]
        http.sleep(10 * (attempt + 1))  # cirrussearch-too-busy-error comes back with HTTP 200
    raise RuntimeError(f"Wikidata search for {name!r}: {error.get('info')}")


def from_wikidata(http: Http, name: str, lat: float, lon: float, max_km: float) -> Place | None:
    qids = search(http, name)
    found = wiki.entities(http, qids) if qids else {}
    skip = set(config.settings()["places"]["skip_classes"])
    for qid in qids:
        entity = found.get(qid, {})
        classes = set(wiki.linked_qids(entity, ["P31"]))
        if (at := coords(entity)) and km(lat, lon, *at) <= max_km:
            return None if classes & skip else Place(name=name, kind="", lat=at[0], lon=at[1], source=f"wikidata:{qid}")
    return None


def from_osm(http: Http, name: str, lat: float, lon: float, max_km: float) -> Place | None:
    dlat = max_km / 111.32
    dlon = max_km / (111.32 * math.cos(math.radians(lat)))
    response = http.get(
        NOMINATIM,
        params={
            "q": name,
            "format": "jsonv2",
            "limit": 3,
            "bounded": 1,
            "viewbox": f"{lon - dlon},{lat + dlat},{lon + dlon},{lat - dlat}",
        },
    )
    response.raise_for_status()
    hit = next((h for h in response.json() if h.get("name", "").lower() == name.lower()), None)
    if hit is None:
        return None
    return Place(
        name=name,
        kind="",
        lat=float(hit["lat"]),
        lon=float(hit["lon"]),
        source=f"osm:{hit['osm_type']}/{hit['osm_id']}",
    )


def find(con: duckdb.DuckDBPyConnection, slug: str, *, http: Http, refresh: bool = False, client=None) -> Path:
    """Gemma lists the named places in the story; Wikidata, then OpenStreetMap, place each one near the pin."""
    entry = entries.get(con, slug)
    question = dig.load(con, entry.question_id)
    text = story_text(entry.path.read_text())
    countries = {c.iso2: c.name for c in config.scope().countries}
    client = client or llm.Ollama()
    listed: list[Named] = []
    for part in [p for p in text.split("\n\n") if p.strip() and not p.startswith("## ")]:
        named, _ = llm.chat_json(
            con,
            llm.prompt("places"),
            {"place": question.place, "country": countries.get(question.country, question.country), "text": part},
            NamedList,
            step="places",
            entity=slug,
            refresh=refresh,
            client=client,
            model=client.model_for("places"),
        )
        listed += named.places
    listed = by_suffix(text, config.settings()["places"]["suffixes"]) + listed
    front, _ = lint.split_entry(entry.path.read_text())
    pin = front["pin"]
    max_km = config.settings()["places"]["max_km"]
    out: list[dict] = []
    for n in in_text(listed, text, question.place):
        if n.kind in config.settings()["places"]["skip_kinds"]:
            continue
        found = from_wikidata(http, n.name, pin["lat"], pin["lon"], max_km) or from_osm(
            http, n.name, pin["lat"], pin["lon"], max_km
        )
        if found:
            out.append(found.model_copy(update={"kind": n.kind}).model_dump())
    target = path(slug)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(yaml.safe_dump(out, sort_keys=False, allow_unicode=True))
    return target


def load(slug: str) -> list[dict]:
    p = path(slug)
    return (yaml.safe_load(p.read_text()) or []) if p.exists() else []
