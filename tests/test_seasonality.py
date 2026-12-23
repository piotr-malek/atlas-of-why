from datetime import UTC, datetime

import numpy as np
import pytest

from atlas import config, seasonality

NOW = datetime(2026, 12, 12, tzinfo=UTC)


def point() -> config.Point:
    return config.Point(id="p", name="P", country="IN", pin=config.LatLon(lat=10.0, lon=80.0))


def test_tile_name_follows_the_jrc_grid():
    assert seasonality.tile_name(22.57, 88.43) == "seasonality-0000200000-0001040000.tif"
    assert seasonality.tile_name(9.4, 76.42) == "seasonality-0000280000-0001000000.tif"


def test_stats_split_permanent_and_seasonal_water():
    data = np.zeros((101, 101), dtype="uint8")
    data[:, :50] = 12
    data[:, 50:60] = 4
    data[0, 0] = 255
    bounds = (79.99, 9.99, 80.01, 10.01)
    row = seasonality.stats(data, bounds, point(), radius_km=5, tile="t", fetched_at=NOW)
    assert row.pixels == 101 * 101 - 1
    assert row.permanent_share == pytest.approx(5049 / 10200, abs=1e-4)
    assert row.seasonal_share == pytest.approx(1010 / 10200, abs=1e-4)
    assert row.water_share == pytest.approx(row.permanent_share + row.seasonal_share, abs=1e-4)
    assert (row.median_months, row.median_seasonal_months) == (12.0, 4.0)
    assert row.pin_months == 4
    assert (row.west, row.north) == (79.99, 10.01)


def test_stats_radius_limits_the_pixels():
    data = np.full((101, 101), 12, dtype="uint8")
    bounds = (79.99, 9.99, 80.01, 10.01)
    small = seasonality.stats(data, bounds, point(), radius_km=0.5, tile="t", fetched_at=NOW)
    large = seasonality.stats(data, bounds, point(), radius_km=1.0, tile="t", fetched_at=NOW)
    assert 0 < small.pixels < large.pixels
    assert small.pin_months == 12


def test_overlay_colours_by_class_and_leaves_dry_land_clear():
    rgba = seasonality.overlay_rgba(np.array([[0, 2, 12]], dtype="uint8"))
    assert rgba[0, 0, 3] == 0
    assert tuple(rgba[0, 1, :3]) == (0x84, 0xB8, 0xDD)
    assert tuple(rgba[0, 2, :3]) == (0x0B, 0x43, 0x74)


def test_command_skips_a_point_when_the_tile_is_not_a_raster(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from atlas import data_cli, pointstate

    def outage_page(name, cache):
        cache.mkdir(parents=True, exist_ok=True)
        (cache / name).write_text("<html>temporary unavailability</html>")
        return cache / name

    monkeypatch.setattr(config, "points", lambda: [point()])
    monkeypatch.setattr(seasonality, "fetch_tile", outage_page)
    cache = tmp_path / "cache"
    result = CliRunner().invoke(data_cli.app, ["seasonality", "--root", str(tmp_path), "--cache", str(cache)])
    assert result.exit_code == 0, result.output
    assert "skipped" in result.output
    assert list(cache.glob("*")) == []
    assert not pointstate.load(tmp_path, "jrc")
