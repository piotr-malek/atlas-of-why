import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from atlas import config, data_cli, pointstate
from atlas.contracts.era5 import point_dir
from atlas.sources import era5

runner = CliRunner()


def invoke(*args):
    result = runner.invoke(data_cli.app, list(args))
    assert result.exit_code == 0, result.output
    return result.output


@pytest.fixture
def calls(monkeypatch):
    log = []
    monkeypatch.setattr(era5, "backfill_normals", lambda http, p, root, at: log.append(("normals", p.id)))
    monkeypatch.setattr(era5, "refresh_recent", lambda http, p, root, today, at: log.append(("recent", p.id)) or [])
    return log


def test_era5_soft_skips_while_the_extractor_is_a_stub(tmp_path):
    out = invoke("era5", "--root", str(tmp_path), "--new-only")
    assert "::notice title=era5::skipped: task 1" in out
    assert not pointstate.state_path(tmp_path, "era5").exists()


def test_era5_new_only_backfills_new_points_and_marks_them(tmp_path, calls):
    invoke("era5", "--root", str(tmp_path), "--new-only")
    ids = [p.id for p in config.points()]
    assert calls == [(step, i) for i in ids for step in ("normals", "recent")]
    assert set(pointstate.load(tmp_path, "era5")) == set(ids)
    calls.clear()
    invoke("era5", "--root", str(tmp_path), "--new-only")
    assert calls == []


def test_era5_new_only_respects_the_cap(tmp_path, calls, monkeypatch):
    settings = {**config.settings(), "open_meteo": {"max_new_points_per_run": 1}}
    monkeypatch.setattr(config, "settings", lambda: settings)
    out = invoke("era5", "--root", str(tmp_path), "--new-only")
    assert calls == [("normals", "salt-lake"), ("recent", "salt-lake")]
    assert "2 new points left" in out


def test_era5_moved_point_is_refetched_from_scratch(tmp_path, calls):
    for point in config.points():
        pointstate.mark(tmp_path, "era5", point, data_cli.era5_key)
    state = pointstate.load(tmp_path, "era5")
    state["kuttanad"] = "old"
    pointstate.state_path(tmp_path, "era5").write_text(json.dumps(state))
    stale = point_dir(tmp_path, "kuttanad") / "normals.parquet"
    stale.parent.mkdir(parents=True)
    stale.write_text("old pin")
    invoke("era5", "--root", str(tmp_path), "--new-only")
    assert calls == [("normals", "kuttanad"), ("recent", "kuttanad")]
    assert not stale.exists()


def test_era5_weekly_refreshes_only_backfilled_points(tmp_path, calls):
    salt_lake = next(p for p in config.points() if p.id == "salt-lake")
    pointstate.mark(tmp_path, "era5", salt_lake, data_cli.era5_key)
    invoke("era5", "--root", str(tmp_path))
    assert calls == [("recent", "salt-lake")]


def test_era5_key_ignores_fields_that_do_not_move_the_pin():
    point = config.points()[0]
    renamed = point.model_copy(update={"name": "Other"})
    moved = point.model_copy(update={"pin": config.LatLon(lat=0, lon=0)})
    fp = pointstate.fingerprint
    assert fp(point, data_cli.era5_key) == fp(renamed, data_cli.era5_key)
    assert fp(point, data_cli.era5_key) != fp(moved, data_cli.era5_key)


def test_publish_writes_the_github_output(tmp_path, monkeypatch):
    monkeypatch.setattr(data_cli.databranch, "publish", lambda root, paths, message: paths == ["raw/era5", "state"])
    output = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    invoke("publish", "--root", str(tmp_path), "--path", "raw/era5", "--path", "state", "--message", "m")
    assert output.read_text() == "published=true\n"


@pytest.fixture
def fake_space(monkeypatch):
    from datetime import UTC, datetime, timedelta

    import numpy as np

    from atlas import space

    reads = []
    base = datetime.now(UTC).replace(microsecond=0) - timedelta(days=1)

    def search(http, point, start, end, max_cloud):
        months = [base - timedelta(days=31 * i) for i in range(3)] if end - start > timedelta(days=60) else [base]
        return [
            space.Scene(
                scene_id=f"{point.id}-{m:%Y%m%d}-{k}",
                datetime=m - timedelta(days=k),
                cloud_cover=k,
                green="g",
                swir16="s",
                scl="c",
                visual=f"v-{m:%Y%m%d}",
            )
            for m in months
            for k in range(2)
        ]

    def evaluate(scene, point, now, reader=None):
        reads.append(scene.scene_id)
        clear = scene.scene_id.endswith("-0")
        return space.SceneRow(
            point_id=point.id,
            scene_id=scene.scene_id,
            datetime=scene.datetime,
            scene_cloud_cover=scene.cloud_cover,
            aoi_clear_share=0.9 if clear else 0.1,
            water_fraction=0.25,
            usable=clear,
            visual_href=scene.visual,
            fetched_at=now,
        )

    settings = {**config.settings(), "space": {**config.settings()["space"], "max_new_points_per_run": 5}}
    monkeypatch.setattr(config, "settings", lambda: settings)
    monkeypatch.setattr(space, "search", search)
    monkeypatch.setattr(space, "evaluate", evaluate)
    monkeypatch.setattr(space, "read_visual", lambda href, point: np.full((3, 4, 4), 90, dtype="uint8"))
    return reads


def test_space_new_only_backfills_marks_and_renders(tmp_path, fake_space):
    from atlas import space

    out = tmp_path / "out"
    invoke("space", "--root", str(tmp_path), "--out", str(out), "--new-only")
    water = [p.id for p in config.points() if p.water]
    assert set(pointstate.load(tmp_path, "space")) == set(water)
    assert len(space.read_rows(space.scenes_path(tmp_path, "salt-lake"))) == 4
    images = json.loads(pointstate.state_path(tmp_path, "space_images").read_text())
    assert sorted(p.name for p in out.iterdir()) == sorted(v["file"] for v in images.values())
    fake_space.clear()
    invoke("space", "--root", str(tmp_path), "--out", str(out))
    assert fake_space == []


def test_space_moved_point_starts_over(tmp_path, fake_space):
    from atlas import space

    invoke("space", "--root", str(tmp_path), "--out", str(tmp_path / "out"), "--new-only")
    marker = space.scenes_path(tmp_path, "kuttanad").parent / "aoi.json"
    marker.write_text(json.dumps("moved"))
    state = pointstate.load(tmp_path, "space")
    state["kuttanad"] = "moved"
    pointstate.state_path(tmp_path, "space").write_text(json.dumps(state))
    fake_space.clear()
    invoke("space", "--root", str(tmp_path), "--out", str(tmp_path / "out"), "--new-only")
    assert fake_space and all(s.startswith("kuttanad") for s in fake_space)
    assert len(space.read_rows(space.scenes_path(tmp_path, "kuttanad"))) == 4


FIXTURE_MARTS = Path(__file__).parent / "fixtures" / "marts"


def mart_db(tmp_path, climate_rows: list[dict]):
    import duckdb

    db = tmp_path / "dbt.duckdb"
    source = tmp_path / "climate.json"
    source.write_text(json.dumps(climate_rows))
    with duckdb.connect(str(db)) as con:
        con.execute(f"CREATE TABLE mart_entry_climate AS SELECT * FROM read_json('{source}')")
    return db


def test_export_marts_writes_json_and_parquet_and_skips_marts_not_built(tmp_path):
    rows = json.loads((FIXTURE_MARTS / "mart_entry_climate.json").read_text())
    db = mart_db(tmp_path, rows)
    root = tmp_path / "data"
    out = invoke(
        "export-marts",
        "--root",
        str(root),
        "--db",
        str(db),
        "--mart",
        "mart_entry_climate",
        "--mart",
        "mart_entry_facts",
    )
    assert "::notice title=skipped::mart_entry_facts is not built yet" in out
    assert json.loads((root / "marts" / "mart_entry_climate.json").read_text()) == rows
    assert (root / "marts" / "mart_entry_climate.parquet").exists()
    assert not (root / "marts" / "mart_entry_facts.json").exists()


def test_export_marts_refuses_a_row_that_breaks_the_contract(tmp_path):
    rows = json.loads((FIXTURE_MARTS / "mart_entry_climate.json").read_text())
    rows[0]["months"] = rows[0]["months"][:11]
    db = mart_db(tmp_path, rows)
    result = runner.invoke(
        data_cli.app,
        ["export-marts", "--root", str(tmp_path / "data"), "--db", str(db), "--mart", "mart_entry_climate"],
    )
    assert result.exit_code != 0
    assert not (tmp_path / "data" / "marts" / "mart_entry_climate.json").exists()


def test_export_marts_skips_when_dbt_built_nothing(tmp_path):
    out = invoke(
        "export-marts", "--root", str(tmp_path), "--db", str(tmp_path / "none.duckdb"), "--mart", "mart_entry_climate"
    )
    assert "dbt built nothing" in out
    assert not (tmp_path / "marts").exists()


@pytest.fixture
def glofas_calls(monkeypatch):
    from atlas.sources import glofas

    log = []
    monkeypatch.setattr(glofas, "backfill_history", lambda http, p, root, today, at: log.append(("history", p.id)))
    monkeypatch.setattr(glofas, "refresh_recent", lambda http, p, root, today, at: log.append(("recent", p.id)) or [])
    monkeypatch.setattr(glofas, "refresh_forecast", lambda http, p, root, today, at: log.append(("forecast", p.id)))
    return log


def test_glofas_soft_skips_while_the_extractor_is_a_stub(tmp_path):
    out = invoke("glofas", "--root", str(tmp_path), "--new-only")
    assert "::notice title=glofas::skipped: task 3" in out
    assert not pointstate.state_path(tmp_path, "glofas").exists()


def test_glofas_backfills_river_points_then_refreshes_them_weekly(tmp_path, glofas_calls):
    invoke("glofas", "--root", str(tmp_path), "--new-only")
    ids = [p.id for p in config.points() if p.river]
    assert glofas_calls == [(step, i) for i in ids for step in ("history", "recent", "forecast")]
    glofas_calls.clear()
    invoke("glofas", "--root", str(tmp_path), "--new-only")
    assert glofas_calls == []
    invoke("glofas", "--root", str(tmp_path))
    assert glofas_calls == [(step, i) for i in ids for step in ("recent", "forecast")]


def test_glofas_key_follows_the_river_point_not_the_pin():
    point = next(p for p in config.points() if p.river)
    moved_pin = point.model_copy(update={"pin": point.pin.model_copy(update={"lat": point.pin.lat + 0.1})})
    moved_river = point.model_copy(update={"river": point.river.model_copy(update={"lat": point.river.lat + 0.1})})
    assert data_cli.glofas_key(moved_pin) == data_cli.glofas_key(point)
    assert data_cli.glofas_key(moved_river) != data_cli.glofas_key(point)
