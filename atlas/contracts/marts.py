from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ClimateMonth(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    month: int = Field(ge=1, le=12)
    rain_mm: float = Field(ge=0)
    tmax_c: float | None
    tmin_c: float | None


class ClimateRow(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    point_id: str
    months: list[ClimateMonth] = Field(min_length=12, max_length=12)
    annual_rain_mm: float = Field(ge=0)
    wettest_month: int = Field(ge=1, le=12)
    driest_month: int = Field(ge=1, le=12)
    season_start_month: int = Field(ge=1, le=12)
    data_end: date | None
    season_start: date | None
    season_rain_mm: float | None
    season_normal_mm: float | None
    season_pct_of_normal: float | None
    recent_rain_mm: float | None
    recent_normal_mm: float | None
    recent_pct_of_normal: float | None
    as_of: date


class FactRow(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    point_id: str
    fact_id: str
    kind: str
    dataset: Literal["climate_year", "river_pulse", "seen_from_space", "surface_water_seasonality"]
    text: str = Field(min_length=1)
    as_of: date


class CurveDay(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    day: int = Field(ge=1, le=365)
    p10: float = Field(ge=0)
    p50: float = Field(ge=0)
    p90: float = Field(ge=0)


class Discharge(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    date: date
    cms: float = Field(ge=0)


Trend = Literal["rising", "falling", "steady"]


class PulseRow(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    point_id: str
    curve: list[CurveDay] = Field(min_length=365, max_length=365)
    recent: list[Discharge]
    forecast: list[Discharge]
    latest_date: date
    latest_cms: float = Field(ge=0)
    band: Literal["low", "usual", "high"]
    trend_7d: Trend
    forecast_trend: Trend | None
    this_week: str = Field(min_length=1)
    years: int
    as_of: date


class RiverSnapRow(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    point_id: str
    glofas_mean_cms: float
    reach_id: int
    reach_cms: float
    ratio: float
    ok: bool


CONTRACTS: dict[str, type[BaseModel]] = {
    "mart_entry_climate": ClimateRow,
    "mart_entry_facts": FactRow,
    "mart_entry_pulse": PulseRow,
    "mart_entry_river_snap": RiverSnapRow,
}
