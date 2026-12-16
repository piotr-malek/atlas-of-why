from datetime import date, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict


class Era5Row(BaseModel):
    model_config = ConfigDict(frozen=True)

    point_id: str
    date: date
    precipitation_sum_mm: float | None
    temperature_2m_max_c: float | None
    temperature_2m_min_c: float | None
    api_latitude: float
    api_longitude: float
    fetched_at: datetime


PARQUET_COLUMNS = {
    "point_id": "VARCHAR",
    "date": "DATE",
    "precipitation_sum_mm": "DOUBLE",
    "temperature_2m_max_c": "DOUBLE",
    "temperature_2m_min_c": "DOUBLE",
    "api_latitude": "DOUBLE",
    "api_longitude": "DOUBLE",
    "fetched_at": "TIMESTAMP WITH TIME ZONE",
}

NORMALS_START = date(1991, 1, 1)
NORMALS_END = date(2020, 12, 31)
RECENT_DAYS = 90
SEASON_DAYS = 400  # covers a season that started up to 12 months ago [C42]


def point_dir(root: Path, point_id: str) -> Path:
    return root / "raw" / "era5" / f"point={point_id}"
