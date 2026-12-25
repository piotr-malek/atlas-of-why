import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import numpy as np
import pytest

from atlas import config, space
from atlas.http import Http

FIXTURES = Path(__file__).parent / "fixtures" / "space"
NOW = datetime(2026, 12, 12, 6, tzinfo=UTC)


def salt_lake() -> config.Point:
    return next(p for p in config.points() if p.id == "salt-lake")


def scene(scene_id: str, when: datetime, cloud: float = 1.0) -> space.Scene:
    return space.Scene(scene_id=scene_id, datetime=when, cloud_cover=cloud, green="g", swir16="s", scl="c", visual="v")


def row(scene_id: str, when: datetime, usable: bool, fetched_at: datetime = NOW, water: float = 0.3) -> space.SceneRow:
    return space.SceneRow(
        point_id="salt-lake",
        scene_id=scene_id,
        datetime=when,
        scene_cloud_cover=1.0,
        aoi_clear_share=0.9 if usable else 0.2,
        water_fraction=water,
        usable=usable,
        visual_href="v",
        fetched_at=fetched_at,
    )


def test_bbox_is_the_aoi_around_the_pin():
    west, south, east, north = space.bbox(salt_lake())
    assert north - south == pytest.approx(5 / 111.32)
    assert (west + east) / 2 == pytest.approx(88.43)
    assert east - west > north - south


def test_search_follows_next_links_and_keeps_the_filter():
    first = json.loads((FIXTURES / "search_page.json").read_text())
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json=first if len(bodies) == 1 else {"features": [], "links": []})

    http = Http(transport=httpx.MockTransport(handler), sleep=lambda s: None)
    scenes = space.search(http, salt_lake(), date(2026, 11, 12), date(2026, 12, 12), 80)
    assert [s.scene_id for s in scenes] == [f["id"] for f in first["features"]]
    assert scenes[0].green.endswith("/B03.tif") and scenes[0].scl.endswith("/SCL.tif")
    assert bodies[0]["query"] == {"eo:cloud_cover": {"lt": 80}}
    assert bodies[1]["next"] and bodies[1]["query"] == bodies[0]["query"]


def test_clear_share_and_water_fraction_use_scl_classes():
    scl = np.array([[4, 6], [9, 8]])
    green = np.array([[100, 900], [500, 500]])
    swir = np.array([[300, 100], [100, 100]])
    assert space.clear_share(scl) == 0.5
    assert space.water_fraction(green, swir, scl) == 0.5
    assert space.water_fraction(green, swir, np.full((2, 2), 9)) is None


def test_evaluate_marks_usable_at_the_clear_threshold():
    clear = np.full((10, 10), 4)
    clear[:3] = 9
    reader = lambda s, p: (np.ones((10, 10)), np.ones((10, 10)), clear)  # noqa: E731
    assert space.evaluate(scene("a", NOW), salt_lake(), NOW, reader).usable is True
    clear[:4] = 9
    assert space.evaluate(scene("a", NOW), salt_lake(), NOW, reader).usable is False


def test_backfill_candidates_skip_done_months_and_cap_attempts():
    dec, nov, oct_ = (
        datetime(2026, 12, 5, tzinfo=UTC),
        datetime(2026, 11, 5, tzinfo=UTC),
        datetime(2026, 10, 5, tzinfo=UTC),
    )
    scenes = [
        scene("d1", dec, 5),
        scene("n1", nov, 50),
        scene("n2", nov, 2),
        scene("n3", nov + timedelta(days=5), 9),
        scene("n4", nov + timedelta(days=10), 1),
        scene("o1", oct_, 3),
        scene("o2", oct_ + timedelta(days=3), 1),
    ]
    rows = [row("d0", dec, usable=True), row("o9", oct_, usable=False), row("o8", oct_, usable=False)]
    plan = space.backfill_candidates(scenes, rows, per_month=3)
    assert [[s.scene_id for s in month] for month in plan] == [["n4", "n2", "n3"], ["o2"]]


def test_rows_round_trip_and_the_latest_fetch_wins(tmp_path):
    path = tmp_path / "scenes.parquet"
    old = row("a", NOW - timedelta(days=3), usable=False, fetched_at=NOW - timedelta(days=1))
    new = row("a", NOW - timedelta(days=3), usable=True, fetched_at=NOW)
    other = row("b", NOW, usable=True)
    space.write_rows([new, other, old], path)
    assert space.read_rows(path) == [new, other]
    assert [p.name for p in tmp_path.iterdir()] == ["scenes.parquet"]


def test_latest_usable_and_image_name():
    rows = [row("a", NOW, usable=False), row("b", NOW - timedelta(days=5), usable=True)]
    latest = space.latest_usable(rows)
    assert latest.scene_id == "b"
    assert space.image_name(latest) == "salt-lake_20261207.webp"
    assert space.latest_usable(rows[:1]) is None


def test_write_webp_stretches_and_saves(tmp_path):
    rgb = np.zeros((3, 20, 20), dtype="uint8")
    rgb[:, :, 10:] = 60
    rgb[:, 10:, :] += 20
    space.write_webp(rgb, tmp_path / "x.webp", 80)
    from PIL import Image

    image = np.asarray(Image.open(tmp_path / "x.webp"))
    assert image.shape == (20, 20, 3)
    assert image.max() > 200


def test_photo_row_prefers_the_newest_clear_scene_then_the_clearest():
    def seen(scene_id: str, day: int, clear: float) -> space.SceneRow:
        when = datetime(2026, 12, day, tzinfo=UTC)
        return row(scene_id, when, usable=clear >= 0.7).model_copy(update={"aoi_clear_share": clear})

    old, newer, hazy = seen("old", 1, 0.95), seen("newer", 5, 0.92), seen("hazy", 9, 0.75)
    assert space.photo_row([old, hazy, newer]) == newer
    assert space.photo_row([hazy, seen("clearer", 3, 0.85)]).scene_id == "clearer"
    assert space.photo_row([seen("cloudy", 9, 0.4)]) is None
