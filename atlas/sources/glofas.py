from datetime import date, datetime
from pathlib import Path

from atlas.config import Point
from atlas.contracts.glofas import GlofasRow
from atlas.http import Http

TODO = "task 3 (GloFAS extractor): see issue #6"


def fetch(http: Http, point: Point, start: date, end: date) -> dict:
    raise NotImplementedError(TODO)


def parse(body: dict, point_id: str, fetched_at: datetime) -> list[GlofasRow]:
    raise NotImplementedError(TODO)


def write(rows: list[GlofasRow], path: Path) -> None:
    raise NotImplementedError(TODO)


def backfill_history(http: Http, point: Point, root: Path, today: date, fetched_at: datetime) -> Path | None:
    raise NotImplementedError(TODO)


def refresh_recent(http: Http, point: Point, root: Path, today: date, fetched_at: datetime) -> list[Path]:
    raise NotImplementedError(TODO)


def refresh_forecast(http: Http, point: Point, root: Path, today: date, fetched_at: datetime) -> Path:
    raise NotImplementedError(TODO)
