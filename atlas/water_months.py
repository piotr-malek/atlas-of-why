import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np

from atlas import config, seasonality
from atlas.config import Point

# Google's public copy of the JRC monthly history starts in October 2015; JRC's own server is often down
HISTORY = "https://storage.googleapis.com/global-surface-water/"
FOLDERS = {2019: "downloads2/monthly2019", 2020: "downloads2020/monthly2020", 2021: "downloads2021/monthly2021"}
NO_DATA, DRY, WET = 0, 1, 2  # JRC monthly history pixel values
LAND, WATER, HIDDEN, ALL_YEAR = 0, 1, 2, 3
COLOURS = {WATER: ("#2b9ad6", 230), HIDDEN: ("#b9bdb9", 150), ALL_YEAR: ("#0b3c6b", 235)}
ATTRIBUTION = "Source: EC JRC/Google"


def settings() -> dict:
    return config.settings()["water_months"]


def history_url(year: int, month: int, lat: float, lon: float) -> str:
    tile = seasonality.tile_name(lat, lon).removeprefix("seasonality-")
    return f"{HISTORY}{FOLDERS.get(year, 'downloads2/monthly')}/{year}_{month:02d}/{tile}"


def _read(url: str, point: Point) -> tuple[np.ndarray, tuple[float, float, float, float]] | None:
    import rasterio
    from rasterio.errors import RasterioIOError
    from rasterio.windows import bounds as window_bounds
    from rasterio.windows import from_bounds

    west, south, east, north = seasonality.square(point)
    try:
        with rasterio.open(f"/vsicurl/{url}") as src:
            window = from_bounds(west, south, east, north, src.transform).round_offsets().round_lengths()
            data = src.read(1, window=window, boundless=True, fill_value=NO_DATA)
            return data, window_bounds(window, src.transform)
    except RasterioIOError:
        return None  # some year-months were never published


def classify(stacks: dict[int, np.ndarray], min_clear: int, wet_share: float) -> dict[int, np.ndarray]:
    out = {}
    for month, stack in stacks.items():
        clear = (stack == DRY) | (stack == WET)
        n_clear = clear.sum(axis=0)
        n_wet = (stack == WET).sum(axis=0)
        cls = np.full(stack.shape[1:], LAND, dtype="uint8")
        cls[n_clear < min_clear] = HIDDEN
        cls[(n_clear >= min_clear) & (n_wet >= wet_share * np.maximum(n_clear, 1))] = WATER
        out[month] = cls
    seen = sum((c != HIDDEN).astype(int) for c in out.values())
    wet_when_seen = np.all([(c == WATER) | (c == HIDDEN) for c in out.values()], axis=0)
    all_year = wet_when_seen & (seen >= len(out) // 2)
    for cls in out.values():
        cls[all_year & (cls == WATER)] = ALL_YEAR
    return out


def month_rgba(cls: np.ndarray) -> np.ndarray:
    rgba = np.zeros((*cls.shape, 4), dtype="uint8")
    for value, (colour, alpha) in COLOURS.items():
        rgba[cls == value] = [int(colour[i : i + 2], 16) for i in (1, 3, 5)] + [alpha]
    return rgba


def summary(classes: dict[int, np.ndarray], years: tuple[int, int], bounds, fetched_at: datetime) -> dict:
    def share(cls: np.ndarray, *values: int) -> float:
        return round(float(np.isin(cls, values).mean()), 4)

    return {
        "years": list(years),
        "bounds": [round(b, 6) for b in bounds],
        "attribution": ATTRIBUTION,
        "fetched_at": fetched_at.isoformat(),
        "all_year_share": round(float(np.any([c == ALL_YEAR for c in classes.values()], axis=0).mean()), 4),
        "months": [
            {"month": m, "water_share": share(c, WATER, ALL_YEAR), "hidden_share": share(c, HIDDEN)}
            for m, c in sorted(classes.items())
        ],
    }


def run_point(point: Point, root: Path, fetched_at: datetime) -> dict:
    from PIL import Image

    from atlas.space import _gdal_env

    s = settings()
    years = range(s["first_year"], s["last_year"] + 1)
    jobs = [(y, m) for m in range(1, 13) for y in years]
    with _gdal_env(), ThreadPoolExecutor(s["workers"]) as pool:
        reads = list(pool.map(lambda job: _read(history_url(*job, point.pin.lat, point.pin.lon), point), jobs))
    found = [(job, r) for job, r in zip(jobs, reads, strict=True) if r is not None]
    if len(found) < s["min_read_share"] * len(jobs):
        raise RuntimeError(f"{point.id}: only {len(found)} of {len(jobs)} JRC monthly history windows could be read")
    bounds = found[0][1][1]
    stacks = {m: np.stack([r[0] for (_, month), r in found if month == m]) for m in range(1, 13)}
    classes = classify(stacks, s["min_clear_years"], s["wet_share"])
    folder = seasonality.point_dir(root, point.id)
    folder.mkdir(parents=True, exist_ok=True)
    for month, cls in classes.items():
        Image.fromarray(month_rgba(cls), mode="RGBA").save(folder / f"month-{month:02d}.webp", "WEBP", lossless=True)
    result = summary(classes, (s["first_year"], s["last_year"]), bounds, fetched_at) | {"windows_read": len(found)}
    (folder / "months.json").write_text(json.dumps(result, indent=1) + "\n")
    return result
