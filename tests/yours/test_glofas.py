import json
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb
import httpx
import pydantic
import pytest

from atlas import config
from atlas.contracts.glofas import PARQUET_COLUMNS, GlofasRow, point_dir
from atlas.http import Http
from atlas.sources import glofas

FIXTURES = Path(__file__).parents[1] / "fixtures" / "glofas"
FETCHED = datetime(2026, 12, 13, 6, 0, tzinfo=UTC)
TODAY = date(2026, 12, 13)


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text())


def kuttanad() -> config.Point:
    return next(p for p in config.points() if p.id == "kuttanad")


def fake_http(body: dict, calls: list, status: int = 200) -> Http:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(status, json=body)

    return Http(transport=httpx.MockTransport(handler), sleep=lambda s: None)


def read(path: Path) -> list[GlofasRow]:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    rel = con.sql(f"SELECT * FROM read_parquet('{path}') ORDER BY date")
    return [GlofasRow(**dict(zip(rel.columns, row, strict=True))) for row in rel.fetchall()]


def dates(calls: list) -> tuple[str, str]:
    q = dict(calls[0].url.params)
    return q["start_date"], q["end_date"]


def test_fetch_asks_the_flood_api_at_the_river_point_not_the_pin():
    calls = []
    body = glofas.fetch(fake_http(fixture("recent_2026-12-13"), calls), kuttanad(), date(2026, 10, 14), TODAY)
    assert body == fixture("recent_2026-12-13")
    (request,) = calls
    assert (request.url.host, request.url.path) == ("flood-api.open-meteo.com", "/v1/flood")
    q = dict(request.url.params)
    assert (float(q["latitude"]), float(q["longitude"])) == (9.36, 76.54)
    assert q["daily"] == "river_discharge"
    assert dates(calls) == ("2026-10-14", "2026-12-13")


def test_fetch_refuses_a_point_without_a_river():
    calls = []
    with pytest.raises(ValueError):
        glofas.fetch(fake_http({}, calls), kuttanad().model_copy(update={"river": None}), TODAY, TODAY)
    assert calls == []


def test_fetch_raises_on_an_http_error():
    with pytest.raises(httpx.HTTPStatusError):
        glofas.fetch(fake_http({"error": True, "reason": "bad"}, [], 400), kuttanad(), TODAY, TODAY)


def test_parse_makes_one_row_per_day_with_the_coordinates_the_api_returns():
    rows = glofas.parse(fixture("history_sample"), "kuttanad", FETCHED)
    assert len(rows) == 31
    assert rows[0] == GlofasRow(
        point_id="kuttanad",
        date=date(1997, 1, 1),
        river_discharge_cms=33.43,
        api_latitude=9.375,
        api_longitude=76.525024,
        fetched_at=FETCHED,
    )


def test_parse_drops_days_without_a_value():
    body = fixture("recent_2026-12-13")
    body["daily"]["river_discharge"][-2:] = [None, None]
    rows = glofas.parse(body, "kuttanad", FETCHED)
    assert len(rows) == 59
    assert max(r.date for r in rows) == date(2026, 12, 11)


@pytest.mark.parametrize("damage", ["no_daily", "short_column", "bad_date", "negative"])
def test_parse_rejects_a_malformed_response(damage):
    body = fixture("history_sample")
    if damage == "no_daily":
        del body["daily"]
    elif damage == "short_column":
        body["daily"]["river_discharge"].pop()
    elif damage == "bad_date":
        body["daily"]["time"][3] = "1997-02-30"
    else:
        body["daily"]["river_discharge"][5] = -1.0
    with pytest.raises(pydantic.ValidationError):
        glofas.parse(body, "kuttanad", FETCHED)


def test_write_uses_the_contract_columns_and_leaves_no_temp_files(tmp_path):
    rows = glofas.parse(fixture("history_sample"), "kuttanad", FETCHED)
    path = tmp_path / "history.parquet"
    glofas.write(rows, path)
    glofas.write(rows, path)
    described = duckdb.sql(f"DESCRIBE SELECT * FROM read_parquet('{path}')").fetchall()
    assert [(name, kind) for name, kind, *_ in described] == list(PARQUET_COLUMNS.items())
    assert read(path) == rows
    assert [p.name for p in tmp_path.iterdir()] == ["history.parquet"]


def test_backfill_writes_history_from_1997_once(tmp_path):
    calls = []
    http = fake_http(fixture("history_sample"), calls)
    path = glofas.backfill_history(http, kuttanad(), tmp_path, TODAY, FETCHED)
    assert path == point_dir(tmp_path, "kuttanad") / "history.parquet"
    assert dates(calls) == ("1997-01-01", "2026-12-13")
    assert len(read(path)) == 31
    assert glofas.backfill_history(http, kuttanad(), tmp_path, TODAY, FETCHED) is None
    assert len(calls) == 1


def test_refresh_asks_for_the_last_60_days(tmp_path):
    calls = []
    paths = glofas.refresh_recent(fake_http(fixture("recent_2026-12-13"), calls), kuttanad(), tmp_path, TODAY, FETCHED)
    assert dates(calls) == ("2026-10-14", "2026-12-13")
    assert paths == [point_dir(tmp_path, "kuttanad") / "year=2026.parquet"]
    assert len(read(paths[0])) == 61


def test_refresh_splits_rows_by_year(tmp_path):
    paths = glofas.refresh_recent(
        fake_http(fixture("window_2026-01-20"), []), kuttanad(), tmp_path, date(2026, 1, 20), FETCHED
    )
    folder = point_dir(tmp_path, "kuttanad")
    assert paths == [folder / "year=2025.parquet", folder / "year=2026.parquet"]
    assert [len(read(p)) for p in paths] == [41, 20]


def test_refresh_keeps_older_days_and_the_latest_fetch_wins(tmp_path):
    glofas.refresh_recent(fake_http(fixture("recent_2026-12-13"), []), kuttanad(), tmp_path, TODAY, FETCHED)
    first = fixture("recent_2026-12-13")["daily"]
    later = fixture("recent_2026-12-13")
    later["daily"]["time"] = first["time"][7:] + [f"2026-12-{d}" for d in range(14, 21)]
    later["daily"]["river_discharge"] = [v + 1 for v in first["river_discharge"][7:]] + [50.0] * 7
    refetched = datetime(2026, 12, 20, 6, 0, tzinfo=UTC)
    (path,) = glofas.refresh_recent(fake_http(later, []), kuttanad(), tmp_path, date(2026, 12, 20), refetched)
    rows = read(path)
    assert len(rows) == 68
    assert rows[0].date == date(2026, 10, 14) and rows[0].fetched_at == FETCHED
    assert rows[-1].date == date(2026, 12, 20) and rows[-1].fetched_at == refetched
    assert rows[7].river_discharge_cms == first["river_discharge"][7] + 1


def test_refresh_twice_is_idempotent(tmp_path):
    http = fake_http(fixture("recent_2026-12-13"), [])
    (path,) = glofas.refresh_recent(http, kuttanad(), tmp_path, TODAY, FETCHED)
    before = path.read_bytes()
    glofas.refresh_recent(http, kuttanad(), tmp_path, TODAY, FETCHED)
    assert path.read_bytes() == before


def test_forecast_asks_for_the_next_90_days_and_replaces_the_file(tmp_path):
    calls = []
    http = fake_http(fixture("forecast_2026-12-13"), calls)
    path = glofas.refresh_forecast(http, kuttanad(), tmp_path, TODAY, FETCHED)
    assert path == point_dir(tmp_path, "kuttanad") / "forecast.parquet"
    assert dates(calls) == ("2026-12-14", "2027-03-13")
    assert len(read(path)) == 90
    shorter = fixture("forecast_2026-12-13")
    shorter["daily"]["time"] = shorter["daily"]["time"][:30]
    shorter["daily"]["river_discharge"] = shorter["daily"]["river_discharge"][:30]
    glofas.refresh_forecast(fake_http(shorter, []), kuttanad(), tmp_path, TODAY, FETCHED)
    assert len(read(path)) == 30
