import glob
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import duckdb

from atlas import config


@dataclass
class SourceFreshness:
    source: str
    cadence: str
    status: str
    latest_fetch: str | None
    stalest_point_fetch: str | None
    age_days: float | None
    warn_days: int
    error_days: int


def thresholds(cadence: str) -> tuple[int, int]:
    f = config.settings()["freshness"]
    if cadence == "quarterly":
        return f["quarterly_warn_days"], f["quarterly_error_days"]
    return f["warn_days"], f["error_days"]


def check(raw: Path, now: datetime) -> list[SourceFreshness]:
    results = []
    for source, spec in config.settings()["freshness"]["sources"].items():
        warn, error = thresholds(spec["cadence"])
        files = sorted(glob.glob(str(raw / spec["glob"])))
        if not files:
            results.append(SourceFreshness(source, spec["cadence"], "not started", None, None, None, warn, error))
            continue
        latest, stalest = (
            duckdb.connect()
            .execute(
                "SELECT max(last), min(last) FROM ("
                f"SELECT max({spec.get('column', 'fetched_at')}) AS last "
                "FROM read_parquet(?, filename = true, union_by_name = true) "
                "GROUP BY regexp_extract(filename, '(point|country)=[^/]+'))",
                [files],
            )
            .fetchone()
        )
        age = (now - stalest).total_seconds() / 86400
        status = "error" if age > error else "warn" if age > warn else "ok"
        results.append(
            SourceFreshness(
                source, spec["cadence"], status, latest.isoformat(), stalest.isoformat(), round(age, 1), warn, error
            )
        )
    return results


def as_json(results: list[SourceFreshness], now: datetime) -> dict:
    return {"checked_at": now.isoformat(), "sources": [asdict(r) for r in results]}


def table(results: list[SourceFreshness]) -> str:
    icon = {"ok": "✅", "warn": "⚠️", "error": "❌", "not started": "·"}
    lines = [
        "| Source | Cadence | Status | Stalest point fetched | Age (days) | Warn / error |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        when = r.stalest_point_fetch[:10] if r.stalest_point_fetch else "—"
        age = f"{r.age_days:g}" if r.age_days is not None else "—"
        status = f"{icon[r.status]} {r.status}"
        lines.append(f"| {r.source} | {r.cadence} | {status} | {when} | {age} | {r.warn_days} / {r.error_days} |")
    return "\n".join(lines)


def status_markdown(results: list[SourceFreshness], now: datetime) -> str:
    return (
        "# Data status\n\n"
        f"Checked {now:%Y-%m-%d %H:%M} UTC by the weekly heartbeat. Age is for the stalest point of each source.\n\n"
        f"{table(results)}\n"
    )
