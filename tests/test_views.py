import json

from atlas import views


def test_scene_href_points_at_the_true_colour_file():
    assert views.scene_href("S2A_43PFL_20260310_0_L2A") == (
        "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/43/P/FL/2026/3/S2A_43PFL_20260310_0_L2A/TCI.tif"
    )


def test_every_view_in_the_site_has_its_photo_and_its_labels_inside_the_frame():
    for slug, panels in json.loads(views.PANELS.read_text()).items():
        for panel in (p for p in panels if p["kind"] == "view"):
            assert (views.OUT / panel["file"]).exists(), slug
            for label in panel["labels"]:
                assert abs(label["lat"] - panel["lat"]) * 111.32 < panel["km"][1] / 2, label
                assert abs(label["lon"] - panel["lon"]) * 111.32 < panel["km"][0] / 2, label
