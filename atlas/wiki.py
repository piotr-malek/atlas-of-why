import unicodedata
from dataclasses import dataclass
from urllib.parse import quote, unquote, urlsplit

from atlas.http import Http

WIKIDATA = "https://www.wikidata.org/w/api.php"
GRAPH_PROPERTIES = ["P206", "P706", "P4614", "P361", "P131"]
ADMIN_PROPERTIES = ["P131"]
SKIP_LINK_HOSTS = (
    "wikipedia.org",
    "wikimedia.org",
    "wikidata.org",
    "wikivoyage.org",
    "toolforge.org",
    "google.com",
    "books.google.com",
    "worldcat.org",
    "archive.today",
    "archive.ph",
    "openstreetmap.org",
)
ARCHIVE_PREFIX = "web.archive.org/web/"


@dataclass(frozen=True)
class Article:
    site: str
    title: str
    revid: int
    text: str

    @property
    def lang(self) -> str:
        return self.site.split(".")[0]

    @property
    def url(self) -> str:
        return f"https://{self.site}/w/index.php?title={quote(self.title.replace(' ', '_'))}&oldid={self.revid}"


def site_of(sitelink_key: str) -> str | None:
    for suffix, family in (("wikivoyage", "wikivoyage.org"), ("wiki", "wikipedia.org")):
        if sitelink_key.endswith(suffix):
            lang = sitelink_key.removesuffix(suffix).replace("_", "-")
            return f"{lang}.{family}" if lang and lang != "commons" else None
    return None


def entities(http: Http, qids: list[str]) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for i in range(0, len(qids), 50):
        response = http.get(
            WIKIDATA,
            params={
                "action": "wbgetentities",
                "ids": "|".join(qids[i : i + 50]),
                "props": "claims|sitelinks|labels",
                "languages": "en",
                "format": "json",
            },
        )
        response.raise_for_status()
        found.update({k: v for k, v in response.json()["entities"].items() if "missing" not in v})
    return found


def linked_qids(entity: dict, properties: list[str] = GRAPH_PROPERTIES) -> list[str]:
    linked = []
    for prop in properties:
        for claim in entity.get("claims", {}).get(prop, []):
            value = claim.get("mainsnak", {}).get("datavalue", {}).get("value")
            if isinstance(value, dict) and value.get("id") and value["id"] not in linked:
                linked.append(value["id"])
    return linked


def sitelinks(entity: dict) -> dict[str, str]:
    return {site: v["title"] for key, v in entity.get("sitelinks", {}).items() if (site := site_of(key))}


def label(entity: dict) -> str | None:
    return entity.get("labels", {}).get("en", {}).get("value")


def article(http: Http, site: str, title: str) -> Article | None:
    response = http.get(
        f"https://{site}/w/api.php",
        params={
            "action": "query",
            "prop": "extracts|revisions",
            "explaintext": "1",
            "exsectionformat": "wiki",
            "rvprop": "ids",
            "redirects": "1",
            "titles": title,
            "format": "json",
            "formatversion": "2",
        },
    )
    response.raise_for_status()
    page = response.json()["query"]["pages"][0]
    if page.get("missing") or not page.get("extract"):
        return None
    return Article(site, page["title"], page["revisions"][0]["revid"], page["extract"])


def page_length(http: Http, site: str, title: str) -> int:
    response = http.get(
        f"https://{site}/w/api.php",
        params={
            "action": "query",
            "prop": "info",
            "redirects": "1",
            "titles": title,
            "format": "json",
            "formatversion": "2",
        },
    )
    response.raise_for_status()
    return response.json()["query"]["pages"][0].get("length", 0)


def exists(http: Http, site: str, title: str) -> str | None:
    response = http.get(
        f"https://{site}/w/api.php",
        params={
            "action": "query",
            "prop": "pageprops",
            "ppprop": "disambiguation",
            "redirects": "1",
            "titles": title,
            "format": "json",
            "formatversion": "2",
        },
    )
    response.raise_for_status()
    page = response.json()["query"]["pages"][0]
    if page.get("missing") or page.get("invalid") or "disambiguation" in page.get("pageprops", {}):
        return None
    return page["title"]


def links(http: Http, site: str, title: str) -> list[str]:
    params = {
        "action": "query",
        "prop": "links",
        "plnamespace": "0",
        "pllimit": "max",
        "redirects": "1",
        "titles": title,
        "format": "json",
        "formatversion": "2",
    }
    found: list[str] = []
    while True:
        response = http.get(f"https://{site}/w/api.php", params=params)
        response.raise_for_status()
        data = response.json()
        for page in data.get("query", {}).get("pages", []):
            found += [link["title"] for link in page.get("links", [])]
        if "continue" not in data:
            return found
        params = {**params, **data["continue"]}


def descriptions(http: Http, site: str, titles: list[str]) -> dict[str, tuple[str, str]]:
    found: dict[str, tuple[str, str]] = {}
    for start in range(0, len(titles), 50):
        batch = titles[start : start + 50]
        response = http.get(
            f"https://{site}/w/api.php",
            params={
                "action": "query",
                "prop": "description|pageprops",
                "ppprop": "disambiguation",
                "redirects": "1",
                "titles": "|".join(batch),
                "format": "json",
                "formatversion": "2",
            },
        )
        response.raise_for_status()
        query = response.json().get("query", {})
        resolved = {t: t for t in batch}
        for step in ("normalized", "redirects"):
            for pair in query.get(step, []):
                for asked, target in resolved.items():
                    if target == pair["from"]:
                        resolved[asked] = pair["to"]
        pages = {
            page["title"]: page.get("description", "")
            for page in query.get("pages", [])
            if not page.get("missing") and not page.get("invalid") and "disambiguation" not in page.get("pageprops", {})
        }
        found.update({asked: (target, pages[target]) for asked, target in resolved.items() if target in pages})
    return found


def external_links(http: Http, site: str, revid: int) -> list[str]:
    response = http.get(
        f"https://{site}/w/api.php",
        params={"action": "parse", "oldid": revid, "prop": "externallinks", "format": "json", "formatversion": "2"},
    )
    response.raise_for_status()
    return response.json().get("parse", {}).get("externallinks", [])


def _norm(url: str) -> str:
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    return unicodedata.normalize("NFC", unquote(f"{host}{parts.path}".rstrip("/").lower()))


def reference_urls(links: list[str]) -> list[tuple[str, str | None]]:
    archived: dict[str, str] = {}
    for link in links:
        if ARCHIVE_PREFIX in link:
            original = link.split(ARCHIVE_PREFIX, 1)[1].split("/", 1)[-1]
            if original.startswith("http"):
                archived[_norm(original)] = link
    seen: set[str] = set()
    pairs = []
    for link in links:
        if not link.startswith("http"):
            continue
        if ARCHIVE_PREFIX in link:
            original = link.split(ARCHIVE_PREFIX, 1)[1].split("/", 1)[-1]
            if not original.startswith("http"):
                continue
            url, copy = original, link
        else:
            url, copy = link, archived.get(_norm(link))
        host = (urlsplit(url).hostname or "").lower()
        if any(host == h or host.endswith("." + h) for h in SKIP_LINK_HOSTS):
            continue
        key = _norm(url)
        if key not in seen:
            seen.add(key)
            pairs.append((url, copy))
    return pairs
