from datetime import date, datetime, timedelta
from pathlib import Path

from pydantic import BaseModel, model_validator

from atlas.config import Point
from atlas.contracts.glofas import (
    FORECAST_DAYS,
    HISTORY_START,
    PARQUET_COLUMNS,
    RECENT_DAYS,
    GlofasRow,
    point_dir,
)
from atlas.http import Http
from atlas.sources import rows as parquet

URL = "https://flood-api.open-meteo.com/v1/flood"


class Daily(BaseModel):
    time: list[date]
    river_discharge: list[float | None]

    @model_validator(mode="after")
    def same_length(self):
        if len(self.time) != len(self.river_discharge):
            raise ValueError("daily columns differ in length")
        if any(v is not None and v < 0 for v in self.river_discharge):
            raise ValueError("negative discharge")
        return self


class Response(BaseModel):
    latitude: float
    longitude: float
    daily: Daily


def fetch(http: Http, point: Point, start: date, end: date) -> dict:
    if point.river is None:
        raise ValueError(f"{point.id} has no river point")
    response = http.get(
        URL,
        params={
            "latitude": point.river.lat,
            "longitude": point.river.lon,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "daily": "river_discharge",
        },
        cache=False,
    )
    response.raise_for_status()
    return response.json()


def parse(body: dict, point_id: str, fetched_at: datetime) -> list[GlofasRow]:
    parsed = Response.model_validate(body)
    return [
        GlofasRow(
            point_id=point_id,
            date=day,
            river_discharge_cms=cms,
            api_latitude=parsed.latitude,
            api_longitude=parsed.longitude,
            fetched_at=fetched_at,
        )
        for day, cms in zip(parsed.daily.time, parsed.daily.river_discharge, strict=True)
        if cms is not None
    ]


def write(rows: list[GlofasRow], path: Path) -> None:
    parquet.write(rows, path, PARQUET_COLUMNS)


def backfill_history(http: Http, point: Point, root: Path, today: date, fetched_at: datetime) -> Path | None:
    path = point_dir(root, point.id) / "history.parquet"
    if path.exists():
        return None
    write(parse(fetch(http, point, HISTORY_START, today), point.id, fetched_at), path)
    return path


def refresh_recent(http: Http, point: Point, root: Path, today: date, fetched_at: datetime) -> list[Path]:
    rows = parse(fetch(http, point, today - timedelta(days=RECENT_DAYS), today), point.id, fetched_at)
    return parquet.merge_by_year(
        rows, point_dir(root, point.id), GlofasRow, PARQUET_COLUMNS, lambda y: f"year={y}.parquet"
    )


def refresh_forecast(http: Http, point: Point, root: Path, today: date, fetched_at: datetime) -> Path:
    path = point_dir(root, point.id) / "forecast.parquet"
    body = fetch(http, point, today + timedelta(days=1), today + timedelta(days=FORECAST_DAYS))
    write(parse(body, point.id, fetched_at), path)
    return path
