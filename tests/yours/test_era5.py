import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import duckdb
import httpx
import pydantic
import pytest

from atlas import config
from atlas.contracts.era5 import PARQUET_COLUMNS, Era5Row, point_dir
from atlas.http import Http
from atlas.sources import era5

FIXTURES = Path(__file__).parents[1] / "fixtures" / "era5"
FETCHED = datetime(2026, 12, 12, 6, 0, tzinfo=UTC)
VARS = {"precipitation_sum", "temperature_2m_max", "temperature_2m_min"}


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text())


def salt_lake() -> config.Point:
    return next(p for p in config.points() if p.id == "salt-lake")


def fake_http(body: dict, calls: list, status: int = 200) -> Http:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(status, json=body)

    return Http(transport=httpx.MockTransport(handler), sleep=lambda s: None)


def read(path: Path) -> list[Era5Row]:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    rel = con.sql(f"SELECT * FROM read_parquet('{path}') ORDER BY date")
    return [Era5Row(**dict(zip(rel.columns, row, strict=True))) for row in rel.fetchall()]


def params(request: httpx.Request) -> dict[str, str]:
    return dict(request.url.params)


def test_fetch_asks_open_meteo_for_era5_daily_at_the_pin():
    calls = []
    body = era5.fetch(fake_http(fixture("normals_sample"), calls), salt_lake(), date(1991, 1, 1), date(2020, 12, 31))
    assert body == fixture("normals_sample")
    (request,) = calls
    assert (request.url.host, request.url.path) == ("archive-api.open-meteo.com", "/v1/archive")
    q = params(request)
    assert (float(q["latitude"]), float(q["longitude"])) == (22.57, 88.43)
    assert (q["start_date"], q["end_date"]) == ("1991-01-01", "2020-12-31")
    assert set(q["daily"].split(",")) == VARS
    assert (q["models"], q["timezone"]) == ("era5", "auto")


def test_fetch_raises_on_an_http_error():
    with pytest.raises(httpx.HTTPStatusError):
        era5.fetch(
            fake_http({"error": True, "reason": "bad"}, [], 400), salt_lake(), date(2026, 1, 1), date(2026, 1, 2)
        )


def test_parse_makes_one_row_per_day():
    body = fixture("normals_sample")
    rows = era5.parse(body, "salt-lake", FETCHED)
    assert len(rows) == 59
    daily = body["daily"]
    assert rows[0] == Era5Row(
        point_id="salt-lake",
        date=date(1991, 1, 1),
        precipitation_sum_mm=daily["precipitation_sum"][0],
        temperature_2m_max_c=daily["temperature_2m_max"][0],
        temperature_2m_min_c=daily["temperature_2m_min"][0],
        api_latitude=22.5,
        api_longitude=88.5,
        fetched_at=FETCHED,
    )
    assert rows[-1].date == date(1991, 2, 28)


def test_parse_drops_days_era5_has_not_reached_yet():
    rows = era5.parse(fixture("recent_2026-12-12"), "salt-lake", FETCHED)
    assert len(rows) == 85
    assert max(r.date for r in rows) == date(2026, 12, 6)


@pytest.mark.parametrize("damage", ["no_daily", "short_column", "bad_date"])
def test_parse_rejects_a_malformed_response(damage):
    body = fixture("normals_sample")
    if damage == "no_daily":
        del body["daily"]
    elif damage == "short_column":
        body["daily"]["temperature_2m_min"].pop()
    else:
        body["daily"]["time"][3] = "1991-02-30"
    with pytest.raises(pydantic.ValidationError):
        era5.parse(body, "salt-lake", FETCHED)


def test_write_uses_the_contract_columns(tmp_path):
    path = tmp_path / "raw" / "x.parquet"
    era5.write(era5.parse(fixture("normals_sample"), "salt-lake", FETCHED), path)
    described = duckdb.sql(f"DESCRIBE SELECT * FROM read_parquet('{path}')").fetchall()
    assert [(name, kind) for name, kind, *_ in described] == list(PARQUET_COLUMNS.items())


def test_write_round_trips_and_leaves_no_temp_files(tmp_path):
    rows = era5.parse(fixture("normals_sample"), "salt-lake", FETCHED)
    path = tmp_path / "normals.parquet"
    era5.write(rows, path)
    era5.write(rows, path)
    assert read(path) == sorted(rows, key=lambda r: r.date)
    assert [p.name for p in tmp_path.iterdir()] == ["normals.parquet"]


def test_backfill_writes_normals_once(tmp_path):
    calls = []
    http = fake_http(fixture("normals_sample"), calls)
    path = era5.backfill_normals(http, salt_lake(), tmp_path, FETCHED)
    assert path == point_dir(tmp_path, "salt-lake") / "normals.parquet"
    assert len(read(path)) == 59
    assert (params(calls[0])["start_date"], params(calls[0])["end_date"]) == ("1991-01-01", "2020-12-31")
    assert era5.backfill_normals(http, salt_lake(), tmp_path, FETCHED) is None
    assert len(calls) == 1


def test_refresh_asks_for_the_last_90_days(tmp_path):
    calls = []
    paths = era5.refresh_recent(
        fake_http(fixture("recent_2026-12-12"), calls), salt_lake(), tmp_path, date(2026, 12, 12), FETCHED
    )
    assert (params(calls[0])["start_date"], params(calls[0])["end_date"]) == ("2026-09-13", "2026-12-12")
    assert paths == [point_dir(tmp_path, "salt-lake") / "year=2026.parquet"]
    assert len(read(paths[0])) == 85


def test_refresh_splits_rows_by_year(tmp_path):
    paths = era5.refresh_recent(
        fake_http(fixture("window_2026-02-12"), []), salt_lake(), tmp_path, date(2026, 2, 12), FETCHED
    )
    folder = point_dir(tmp_path, "salt-lake")
    assert paths == [folder / "year=2025.parquet", folder / "year=2026.parquet"]
    assert [len(read(p)) for p in paths] == [48, 43]
    assert {r.date.year for r in read(paths[0])} == {2025}


def test_refresh_keeps_older_days_and_the_latest_fetch_wins(tmp_path):
    first = fixture("recent_2026-12-12")
    era5.refresh_recent(fake_http(first, []), salt_lake(), tmp_path, date(2026, 12, 12), FETCHED)

    later = fixture("recent_2026-12-12")
    daily = later["daily"]
    for key in daily:
        daily[key] = daily[key][-30:]
    daily["precipitation_sum"][0] = 99.0
    daily["precipitation_sum"][-1] = 1.5
    daily["temperature_2m_max"][-1] = 27.0
    daily["temperature_2m_min"][-1] = 15.0
    refetched = FETCHED + timedelta(days=7)
    (path,) = era5.refresh_recent(fake_http(later, []), salt_lake(), tmp_path, date(2026, 12, 19), refetched)

    rows = {r.date: r for r in read(path)}
    assert len(rows) == 86
    assert min(rows) == date(2026, 9, 13)
    assert rows[date(2026, 11, 13)].precipitation_sum_mm == 99.0
    assert rows[date(2026, 11, 13)].fetched_at == refetched
    assert rows[date(2026, 12, 12)].precipitation_sum_mm == 1.5
    assert rows[date(2026, 9, 13)].fetched_at == FETCHED


def test_refresh_twice_is_idempotent(tmp_path):
    http = fake_http(fixture("recent_2026-12-12"), [])
    (path,) = era5.refresh_recent(http, salt_lake(), tmp_path, date(2026, 12, 12), FETCHED)
    before = read(path)
    era5.refresh_recent(http, salt_lake(), tmp_path, date(2026, 12, 12), FETCHED)
    assert read(path) == before


def test_recent_reaches_tells_whether_the_year_files_cover_a_date(tmp_path):
    era5.refresh_recent(fake_http(fixture("recent_2026-12-12"), []), salt_lake(), tmp_path, date(2026, 12, 12), FETCHED)
    assert era5.recent_reaches(tmp_path, "salt-lake", date(2026, 9, 13))
    assert not era5.recent_reaches(tmp_path, "salt-lake", date(2026, 9, 12))
    assert not era5.recent_reaches(tmp_path, "kuttanad", date(2026, 9, 12))
