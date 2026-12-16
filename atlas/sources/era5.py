from datetime import date, datetime, timedelta
from pathlib import Path

from pydantic import BaseModel, model_validator

from atlas.config import Point
from atlas.contracts.era5 import NORMALS_END, NORMALS_START, PARQUET_COLUMNS, RECENT_DAYS, Era5Row, point_dir
from atlas.http import Http
from atlas.sources import rows as parquet

URL = "https://archive-api.open-meteo.com/v1/archive"
VARS = ("precipitation_sum", "temperature_2m_max", "temperature_2m_min")


class Daily(BaseModel):
    time: list[date]
    precipitation_sum: list[float | None]
    temperature_2m_max: list[float | None]
    temperature_2m_min: list[float | None]

    @model_validator(mode="after")
    def same_length(self):
        if (
            not len(self.time)
            == len(self.precipitation_sum)
            == len(self.temperature_2m_max)
            == len(self.temperature_2m_min)
        ):
            raise ValueError("daily columns differ in length")
        return self


class Response(BaseModel):
    latitude: float
    longitude: float
    daily: Daily


def fetch(http: Http, point: Point, start: date, end: date) -> dict:
    response = http.get(
        URL,
        params={
            "latitude": point.pin.lat,
            "longitude": point.pin.lon,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "daily": ",".join(VARS),
            "models": "era5",
            "timezone": "auto",
        },
        cache=False,
    )
    response.raise_for_status()
    return response.json()


def parse(body: dict, point_id: str, fetched_at: datetime) -> list[Era5Row]:
    parsed = Response.model_validate(body)
    d = parsed.daily
    return [
        Era5Row(
            point_id=point_id,
            date=day,
            precipitation_sum_mm=rain,
            temperature_2m_max_c=tmax,
            temperature_2m_min_c=tmin,
            api_latitude=parsed.latitude,
            api_longitude=parsed.longitude,
            fetched_at=fetched_at,
        )
        for day, rain, tmax, tmin in zip(
            d.time, d.precipitation_sum, d.temperature_2m_max, d.temperature_2m_min, strict=True
        )
        if not (rain is None and tmax is None and tmin is None)
    ]


def write(rows: list[Era5Row], path: Path) -> None:
    parquet.write(rows, path, PARQUET_COLUMNS)


def recent_reaches(root: Path, point_id: str, since: date) -> bool:
    years = sorted(point_dir(root, point_id).glob("year=*.parquet"))
    return bool(years) and min(r.date for r in parquet.read(years[0], Era5Row)) <= since


def backfill_normals(http: Http, point: Point, root: Path, fetched_at: datetime) -> Path | None:
    path = point_dir(root, point.id) / "normals.parquet"
    if path.exists():
        return None
    write(parse(fetch(http, point, NORMALS_START, NORMALS_END), point.id, fetched_at), path)
    return path


def refresh_recent(
    http: Http, point: Point, root: Path, today: date, fetched_at: datetime, days: int = RECENT_DAYS
) -> list[Path]:
    rows = parse(fetch(http, point, today - timedelta(days=days), today), point.id, fetched_at)
    return parquet.merge_by_year(
        rows, point_dir(root, point.id), Era5Row, PARQUET_COLUMNS, lambda y: f"year={y}.parquet"
    )
