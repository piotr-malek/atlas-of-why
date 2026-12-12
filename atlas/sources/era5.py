from datetime import date, datetime
from pathlib import Path

from atlas.config import Point
from atlas.contracts.era5 import Era5Row
from atlas.http import Http

TODO = "task 1 (ERA5 extractor): see the GitHub issue labelled `yours`"


def fetch(http: Http, point: Point, start: date, end: date) -> dict:
    raise NotImplementedError(TODO)


def parse(body: dict, point_id: str, fetched_at: datetime) -> list[Era5Row]:
    raise NotImplementedError(TODO)


def write(rows: list[Era5Row], path: Path) -> None:
    raise NotImplementedError(TODO)


def backfill_normals(http: Http, point: Point, root: Path, fetched_at: datetime) -> Path | None:
    raise NotImplementedError(TODO)


def refresh_recent(http: Http, point: Point, root: Path, today: date, fetched_at: datetime) -> list[Path]:
    raise NotImplementedError(TODO)
