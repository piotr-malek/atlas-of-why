from datetime import date

from pydantic import BaseModel, ConfigDict


class ClaimSource(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str | None
    url: str
    family: str
    oldid: int | None = None
    lang: str | None = None
    accessed: date | None = None
    archived_url: str | None = None


class PublishedClaim(BaseModel):
    model_config = ConfigDict(extra="ignore")

    claim_id: str
    claim: str
    quote: str
    quote_en: str | None = None
    source: ClaimSource


class Citation(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ref: str
    group_id: str | None = None
    data_fact: str | None = None
    claims: list[PublishedClaim] = []


class ClaimsFile(BaseModel):
    """claims/<slug>.json, written by `atlas publish` and read by source watch [C25]."""

    model_config = ConfigDict(extra="ignore")

    slug: str
    title: str | None
    question_id: str | None
    content_hash: str | None
    published: date
    citations: list[Citation]


CHECK_COLUMNS = {
    "slug": "VARCHAR",
    "claim_id": "VARCHAR",
    "url": "VARCHAR",
    "status": "VARCHAR",
    "match_score": "DOUBLE",
    "checked_at": "TIMESTAMP WITH TIME ZONE",
}
