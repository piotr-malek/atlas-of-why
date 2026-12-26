import os
from dataclasses import dataclass

from atlas.http import Http

API = "https://api.openalex.org/works"
FIELDS = "id,doi,display_name,publication_year,language,abstract_inverted_index,best_oa_location"
MAX_COPIES = 4


@dataclass(frozen=True)
class Work:
    id: str
    title: str
    year: int | None
    lang: str | None
    abstract: str
    doi: str | None
    landing_url: str | None
    pdf_url: str | None
    license: str | None

    @property
    def open_license(self) -> bool:
        return (self.license or "").startswith(("cc-", "cc0", "public-domain"))

    @property
    def url(self) -> str:
        return self.doi or self.landing_url or self.id


def abstract(inverted: dict[str, list[int]] | None) -> str:
    if not inverted:
        return ""
    words = sorted((position, word) for word, positions in inverted.items() for position in positions)
    return " ".join(word for _, word in words)


def parse(result: dict) -> Work:
    location = result.get("best_oa_location") or {}
    return Work(
        id=result["id"],
        title=result.get("display_name") or "",
        year=result.get("publication_year"),
        lang=result.get("language"),
        abstract=abstract(result.get("abstract_inverted_index")),
        doi=result.get("doi"),
        landing_url=location.get("landing_page_url"),
        pdf_url=location.get("pdf_url"),
        license=location.get("license"),
    )


def search(http: Http, query: str, per_page: int) -> list[Work]:
    key = os.environ.get("OPENALEX_API_KEY")
    response = http.get(
        API,
        params={
            "search": query,
            "filter": "is_oa:true,has_abstract:true",
            "per_page": per_page,
            "select": FIELDS,
        },
        secret_params={"api_key": key} if key else None,
    )
    response.raise_for_status()
    return [parse(r) for r in response.json().get("results", [])]


def by_doi(http: Http, doi_url: str) -> tuple[Work, list[str]] | None:
    """The work behind a https://doi.org/ address and the addresses of its open copies."""
    key = os.environ.get("OPENALEX_API_KEY")
    response = http.get(
        f"{API}/{doi_url}", params={"select": f"{FIELDS},locations"}, secret_params={"api_key": key} if key else None
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    result = response.json()
    places = [result.get("best_oa_location") or {}, *(result.get("locations") or [])]
    copies = [place.get(kind) for place in places for kind in ("pdf_url", "landing_page_url")]
    unique = dict.fromkeys(url for url in copies if url and "doi.org/" not in url)
    return parse(result), list(unique)[:MAX_COPIES]
