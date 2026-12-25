from datetime import UTC, datetime

import numpy as np

from atlas import water_months as wm

D, W, N = wm.DRY, wm.WET, wm.NO_DATA


def test_history_url_follows_the_grid_and_the_folder_of_each_release():
    assert wm.history_url(2020, 7, 9.4, 76.42).endswith("/downloads2020/monthly2020/2020_07/0000280000-0001000000.tif")
    assert wm.history_url(2017, 7, 9.4, 76.42).endswith("/downloads2/monthly/2017_07/0000280000-0001000000.tif")


def year_stack(*years: list[int]) -> np.ndarray:
    return np.array([[y] for y in years], dtype="uint8").reshape(len(years), 1, -1)


def test_classify_needs_enough_clear_years_and_half_of_them_wet():
    stacks = {m: year_stack([W, D, N, W], [W, D, N, N], [D, D, N, N], [N, D, N, N]) for m in range(1, 13)}
    cls = wm.classify(stacks, min_clear=3, wet_share=0.5)[1][0]
    assert cls.tolist() == [wm.ALL_YEAR, wm.LAND, wm.HIDDEN, wm.HIDDEN]


def test_classify_marks_water_seen_in_every_clear_month_as_all_year():
    wet = year_stack([W, W], [W, W], [W, D])
    dry = year_stack([W, D], [W, D], [W, D])
    cloudy = year_stack([N, N], [N, N], [N, N])
    stacks = {m: wet for m in range(1, 7)} | {7: cloudy} | {m: dry for m in range(8, 13)}
    classes = wm.classify(stacks, min_clear=3, wet_share=0.5)
    assert classes[1][0].tolist() == [wm.ALL_YEAR, wm.WATER]
    assert classes[7][0].tolist() == [wm.HIDDEN, wm.HIDDEN]
    assert classes[8][0].tolist() == [wm.ALL_YEAR, wm.LAND]


def test_rgba_leaves_land_clear_and_shares_count_pixels():
    cls = np.array([[wm.LAND, wm.WATER, wm.HIDDEN, wm.ALL_YEAR]], dtype="uint8")
    rgba = wm.month_rgba(cls)
    assert rgba[0, 0, 3] == 0
    assert tuple(rgba[0, 1, :3]) == (0x2B, 0x9A, 0xD6)
    assert tuple(rgba[0, 3, :3]) == (0x0B, 0x3C, 0x6B)
    out = wm.summary({1: cls}, (2000, 2021), (1, 2, 3, 4), datetime(2026, 12, 22, tzinfo=UTC))
    assert out["months"] == [{"month": 1, "water_share": 0.5, "hidden_share": 0.25}]
    assert out["all_year_share"] == 0.25
