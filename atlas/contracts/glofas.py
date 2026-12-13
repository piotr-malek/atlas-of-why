from datetime import date, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class GlofasRow(BaseModel):
    model_config = ConfigDict(frozen=True)

    point_id: str
    date: date
    river_discharge_cms: float = Field(ge=0)
    api_latitude: float
    api_longitude: float
    fetched_at: datetime


PARQUET_COLUMNS = {
    "point_id": "VARCHAR",
    "date": "DATE",
    "river_discharge_cms": "DOUBLE",
    "api_latitude": "DOUBLE",
    "api_longitude": "DOUBLE",
    "fetched_at": "TIMESTAMP WITH TIME ZONE",
}

HISTORY_START = date(1997, 1, 1)  # Open-Meteo Flood returns nulls before this day (checked 2026-12-13)
CLIMATOLOGY_START = date(1997, 1, 1)
CLIMATOLOGY_END = date(2021, 12, 31)  # GloFAS reanalysis ends Jul 2022; later days come from the forecast archive
RECENT_DAYS = 60
FORECAST_DAYS = 90


def point_dir(root: Path, point_id: str) -> Path:
    return root / "raw" / "glofas" / f"point={point_id}"
