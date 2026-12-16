import geopandas as gpd
import pytest
from shapely.geometry import box

from atlas import config, hydro


@pytest.fixture
def data(tmp_path):
    basins = gpd.GeoDataFrame(
        {
            "HYBAS_ID": [1, 2, 3, 4],
            "NEXT_DOWN": [2, 0, 0, 0],
            "MAIN_BAS": [2, 2, 3, 4],
            "ENDO": [0, 0, 2, 0],
            "COAST": [0, 0, 0, 1],
            "SUB_AREA": [10.0, 10.0, 10.0, 10.0],
            "UP_AREA": [10.0, 20.0, 10.0, 10.0],
        },
        geometry=[box(80, 10, 81, 11), box(80, 9, 81, 10), box(82, 10, 83, 11), box(80, 11, 81, 12)],
        crs="EPSG:4326",
    )
    marine = gpd.GeoDataFrame(
        {"name": ["Bay of Bengal", "Gulf of Thailand", "Atlantis Sea"], "featurecla": "sea", "wikidataid": None},
        geometry=[box(79, 7, 82, 8.9), box(80, 12.1, 81, 13), box(80, 9, 81, 9.5)],
        crs="EPSG:4326",
    )
    basins.to_parquet(tmp_path / hydro.FILES["basins"])
    marine.to_parquet(tmp_path / hydro.FILES["marine"])
    return hydro.Hydro(tmp_path)


def test_norm_ignores_case_and_accents():
    assert hydro.norm("Gulf of Khambhät") == hydro.norm("gulf of  khambhat")
    assert hydro.sea_halves()[hydro.norm("INDIAN OCEAN")] == "indian_ocean"


def test_inland_basin_has_no_outlet_sea(data):
    place = data.locate(10.5, 82.5)
    assert (place.half, place.outlet_sea, place.endo) == ("inland", None, 2)


def test_upstream_basin_takes_the_sea_nearest_its_outlet(data):
    place = data.locate(10.5, 80.5)
    assert (place.basin_id, place.main_basin_id) == (1, 2)
    assert (place.outlet_sea, place.half) == ("Bay of Bengal", "indian_ocean")


def test_coastal_basin_takes_the_sea_nearest_the_point(data):
    place = data.locate(11.9, 80.5)
    assert (place.outlet_sea, place.half) == ("Gulf of Thailand", "pacific")


def test_point_outside_every_basin_uses_the_nearest_sea(data):
    place = data.locate(8.95, 85.0)
    assert place.basin_id is None and place.half == "indian_ocean"


def test_unknown_seas_are_ignored(data):
    assert "Atlantis Sea" not in set(data.marine["name"])


def test_override_replaces_the_half(data, monkeypatch):
    rule = config.HydroOverride(name="Test lake", bbox=(80, 10, 81, 11), half="inland", reason="test")
    monkeypatch.setattr(config, "hydro_overrides", lambda: [rule])
    place = data.locate(10.5, 80.5)
    assert (place.half, place.outlet_sea, place.override) == ("inland", None, "Test lake")


def test_systems_need_every_rule_in_a_block_and_any_block():
    season = config.Season(
        id="t",
        name="T",
        half="indian_ocean",
        theme="t",
        excluded_kinds=[],
        systems=[
            config.System(
                id="delta",
                name="Delta",
                countries=["IN"],
                match=[{"main_basins_of": [{"name": "a", "at": [0, 0]}]}, {"bbox": [80, 9, 81, 11]}],
            ),
            config.System(
                id="coast",
                name="Coast",
                countries=["IN"],
                match={"seas": ["Bay of Bengal"], "max_km_from_coast": 30},
            ),
            config.System(id="other_country", name="X", countries=["LK"], match={"countries_only": True}),
        ],
    )
    near = hydro.Place(1, 2, 0, 0, "Bay of Bengal", "Bay of Bengal", 12.0, "indian_ocean")
    far = hydro.Place(9, 9, 0, 0, "Bay of Bengal", "Bay of Bengal", 80.0, "indian_ocean")
    assert hydro.systems_for(near, 10.5, 80.5, "IN", season, {"delta": {7}}) == ["delta", "coast"]
    assert hydro.systems_for(far, 20.0, 85.0, "IN", season, {"delta": {9}}) == ["delta"]
    assert hydro.systems_for(far, 20.0, 85.0, "IN", season, {"delta": {7}}) == []


def test_largest_reach_takes_the_biggest_discharge_within_the_radius(tmp_path):
    from shapely.geometry import LineString

    rivers = gpd.GeoDataFrame(
        {"HYRIV_ID": [1, 2, 3], "DIS_AV_CMS": [40.0, 300.0, 900.0]},
        geometry=[
            LineString([(80.00, 10.00), (80.01, 10.01)]),
            LineString([(80.03, 10.00), (80.03, 10.02)]),
            LineString([(80.20, 10.00), (80.20, 10.02)]),
        ],
        crs="EPSG:4326",
    )
    rivers.to_parquet(tmp_path / hydro.FILES["rivers"])
    reach = hydro.Hydro(tmp_path).largest_reach(10.0, 80.0)
    assert (reach.reach_id, reach.discharge_cms) == (2, 300.0)
    assert 3.0 < reach.km < 3.5
    assert hydro.Hydro(tmp_path).largest_reach(12.0, 82.0) is None


def test_river_cell_prefers_the_cell_the_flood_api_snapped_to(tmp_path):
    import duckdb

    from atlas import data_cli
    from atlas.contracts.glofas import point_dir

    point = next(p for p in config.points() if p.river)
    assert data_cli.river_cell(tmp_path, point) == (point.river.lat, point.river.lon)
    folder = point_dir(tmp_path, point.id)
    folder.mkdir(parents=True)
    target = folder / "history.parquet"
    duckdb.execute(
        f"COPY (SELECT 9.375::DOUBLE AS api_latitude, 76.525::DOUBLE AS api_longitude) TO '{target}' (FORMAT parquet)"
    )
    assert data_cli.river_cell(tmp_path, point) == (9.375, 76.525)


def test_great_circle_km_matches_a_degree_of_latitude():
    assert hydro.great_circle_km(10, 80, 11, 80) == pytest.approx(111.2, abs=0.1)


def test_hotspots_place_writes_one_row_per_qid_like_stg_hotspots(data, tmp_path):
    import duckdb
    from typer.testing import CliRunner

    from atlas import data_cli

    root = tmp_path / "root"
    for country, fetched in [("IN", "2026-12-01"), ("LK", "2026-12-02")]:
        folder = root / "raw" / "wikidata" / f"country={country}"
        folder.mkdir(parents=True)
        duckdb.sql(
            f"COPY (SELECT 'Q9' AS qid, '{country}' AS country, 10.5 AS lat, 80.5 AS lon, ['Q4022'] AS p31, "
            f"TIMESTAMP '{fetched}' AS fetched_at) TO '{folder / 'hotspots.parquet'}' (FORMAT parquet)"
        )
    result = CliRunner().invoke(data_cli.app, ["hotspots-place", "--root", str(root), "--hydro-dir", str(tmp_path)])
    assert result.exit_code == 0, result.output
    rows = duckdb.sql(f"SELECT qid FROM '{root / 'raw' / 'wikidata' / 'place.parquet'}'").fetchall()
    assert rows == [("Q9",)]
