import hashlib
import html
import re
from dataclasses import dataclass
from datetime import datetime

import duckdb

from atlas import config
from atlas.http import Http

API = "https://www.gov.uk/api/content/foreign-travel-advice/"
PAGE = "https://www.gov.uk/foreign-travel-advice/"
WHOLE = {"avoid_all_travel_to_whole_country", "avoid_all_but_essential_travel_to_whole_country"}
PARTS = {"avoid_all_travel_to_parts", "avoid_all_but_essential_travel_to_parts"}
STALE_DAYS = 90


@dataclass(frozen=True)
class Advice:
    country: str
    fetched_at: datetime
    alert_status: list[str]
    summary: str
    url: str

    @property
    def level(self) -> str:
        if WHOLE & set(self.alert_status):
            return "whole_country"
        if PARTS & set(self.alert_status):
            return "parts"
        return "none"

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(f"{sorted(self.alert_status)}|{self.summary}".encode()).hexdigest()[:16]


def text_of(fragment: str) -> str:
    fragment = re.sub(r"</(p|li|h\d)>", "\n", fragment)
    plain = html.unescape(re.sub(r"<[^>]+>", " ", fragment))
    lines = [" ".join(line.split()) for line in plain.splitlines()]
    return "\n".join(line for line in lines if line)


def areas_section(body: str) -> str:
    match = re.search(
        r"<h2[^>]*>\s*Areas where\s+(?:<abbr[^>]*>)?FCDO(?:</abbr>)?\s+advises against travel.*?</h2>", body, re.S
    )
    if not match:
        return ""
    rest = body[match.end() :]
    end = re.search(r"<h2", rest)
    return text_of(rest[: end.start()] if end else rest)


def parse(country: str, page: dict, fetched_at: datetime, url: str) -> Advice:
    details = page["details"]
    warnings = next((p for p in details.get("parts", []) if p.get("slug") == "warnings-and-insurance"), None)
    summary = areas_section(warnings["body"]) if warnings else ""
    return Advice(country, fetched_at, list(details.get("alert_status") or []), summary, url)


def fetch(http: Http, country: config.Country, fetched_at: datetime) -> Advice:
    response = http.get(API + country.advice_slug, cache=False)
    response.raise_for_status()
    return parse(country.iso2, response.json(), fetched_at, PAGE + country.advice_slug)


def store(con: duckdb.DuckDBPyConnection, advice: Advice) -> None:
    con.execute(
        "INSERT INTO advice VALUES (?, ?, ?, ?, ?)",
        [advice.country, advice.fetched_at, advice.alert_status, advice.summary, advice.url],
    )


def latest(con: duckdb.DuckDBPyConnection, country: str) -> Advice | None:
    row = con.execute(
        "SELECT country, fetched_at, alert_status, summary, url FROM advice WHERE country = ? "
        "ORDER BY fetched_at DESC LIMIT 1",
        [country],
    ).fetchone()
    return Advice(row[0], row[1], list(row[2] or []), row[3] or "", row[4]) if row else None


def at(con: duckdb.DuckDBPyConnection, country: str, fetched_at: datetime) -> Advice | None:
    row = con.execute(
        "SELECT country, fetched_at, alert_status, summary, url FROM advice WHERE country = ? AND fetched_at = ?",
        [country, fetched_at],
    ).fetchone()
    return Advice(row[0], row[1], list(row[2] or []), row[3] or "", row[4]) if row else None


def decide(con: duckdb.DuckDBPyConnection, slug: str, country: str, decision: str, quote: str) -> Advice:
    current = latest(con, country)
    if current is None:
        raise ValueError(f"no stored advice for {country}; run `atlas advice {country}` first")
    con.execute(
        "INSERT INTO advice_decisions (slug, decision, advice_fetched_at, quote) VALUES (?, ?, ?, ?)",
        [slug, decision, current.fetched_at, quote],
    )
    return current


@dataclass(frozen=True)
class Effect:
    go_with_locals: bool
    travel_nudges: bool
    reason: str
    stale: bool


def effect(con: duckdb.DuckDBPyConnection, slug: str, country: str, now: datetime) -> Effect:
    current = latest(con, country)
    if current is None:
        return Effect(False, False, f"no travel advice stored for {country}", stale=True)
    stale = (now - current.fetched_at).days > STALE_DAYS
    if current.level == "whole_country":
        return Effect(False, False, f"FCDO advises against travel to all of {country}", stale)
    if current.level == "none":
        return Effect(True, True, "no FCDO travel warnings", stale)
    row = con.execute(
        "SELECT decision, advice_fetched_at FROM advice_decisions WHERE slug = ? ORDER BY decided_at DESC LIMIT 1",
        [slug],
    ).fetchone()
    if row is None:
        return Effect(False, False, f"FCDO warns against parts of {country}; this entry needs a decision", stale)
    decided_on = at(con, country, row[1])
    if decided_on is None or decided_on.fingerprint != current.fingerprint:
        return Effect(False, False, f"FCDO advice for {country} changed since the decision; decide again", stale)
    allowed = row[0] == "ok"
    reason = "outside the areas FCDO warns against" if allowed else "inside an area FCDO warns against"
    return Effect(allowed, allowed, reason, stale)
