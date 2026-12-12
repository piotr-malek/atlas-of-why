import math
from datetime import datetime
from pathlib import Path

import numpy as np
from pydantic import BaseModel

from atlas.config import Point
from atlas.hydro import download

TILES = "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GSWE/Aggregated/LATEST/seasonality/tiles/"
TILE_PX = 40000
PX_DEG = 0.00025
NOT_WATER = 0
RADII_KM = (0.5, 2.0)
CLASSES = [(1, 3), (4, 6), (7, 9), (10, 11), (12, 12)]
RAMP = ["#84b8dd", "#5f9ccd", "#3b7fba", "#1f619b", "#0b4374"]
ATTRIBUTION = "Source: EC JRC/Google"


class Stats(BaseModel):
    point_id: str
    radius_km: float
    pixels: int
    water_share: float
    permanent_share: float
    seasonal_share: float
    median_months: float | None
    median_seasonal_months: float | None
    pin_months: int | None
    tile: str
    west: float
    south: float
    east: float
    north: float
    fetched_at: datetime


COLUMNS = {
    "point_id": "VARCHAR",
    "radius_km": "DOUBLE",
    "pixels": "INTEGER",
    "water_share": "DOUBLE",
    "permanent_share": "DOUBLE",
    "seasonal_share": "DOUBLE",
    "median_months": "DOUBLE",
    "median_seasonal_months": "DOUBLE",
    "pin_months": "INTEGER",
    "tile": "VARCHAR",
    "west": "DOUBLE",
    "south": "DOUBLE",
    "east": "DOUBLE",
    "north": "DOUBLE",
    "fetched_at": "TIMESTAMP WITH TIME ZONE",
}


def tile_name(lat: float, lon: float) -> str:
    row = int((80 - lat) / PX_DEG) // TILE_PX * TILE_PX  # the JRC GSW grid starts at 180W 80N
    col = int((lon + 180) / PX_DEG) // TILE_PX * TILE_PX
    return f"seasonality-{row:010d}-{col:010d}.tif"


def point_dir(root: Path, point_id: str) -> Path:
    return root / "raw" / "jrc" / f"point={point_id}"


def square(point: Point) -> tuple[float, float, float, float]:
    half_km = point.aoi_km / 2
    dlat = half_km / 111.32
    dlon = half_km / (111.32 * math.cos(math.radians(point.pin.lat)))
    return point.pin.lon - dlon, point.pin.lat - dlat, point.pin.lon + dlon, point.pin.lat + dlat


def read_square(tile: Path, point: Point) -> tuple[np.ndarray, tuple[float, float, float, float]]:
    import rasterio
    from rasterio.windows import from_bounds

    west, south, east, north = square(point)
    with rasterio.open(tile) as src:
        window = from_bounds(west, south, east, north, src.transform).round_offsets().round_lengths()
        data = src.read(1, window=window, boundless=True, fill_value=NOT_WATER)
        left, bottom, right, top = rasterio.windows.bounds(window, src.transform)
    return data, (left, bottom, right, top)


def distances_km(shape: tuple[int, int], bounds: tuple[float, float, float, float], lat: float, lon: float):
    left, bottom, right, top = bounds
    rows, cols = shape
    ys = top - (np.arange(rows) + 0.5) * (top - bottom) / rows
    xs = left + (np.arange(cols) + 0.5) * (right - left) / cols
    dy = (ys[:, None] - lat) * 111.32
    dx = (xs[None, :] - lon) * 111.32 * math.cos(math.radians(lat))
    return np.hypot(dx, dy)


def stats(data: np.ndarray, bounds, point: Point, radius_km: float, tile: str, fetched_at: datetime) -> Stats:
    near = distances_km(data.shape, bounds, point.pin.lat, point.pin.lon)
    inside = data[near <= radius_km]
    valid = inside[inside <= 12]
    water = valid[valid >= 1]
    seasonal = water[water < 12]
    share = lambda part: round(part.size / valid.size, 4) if valid.size else 0.0  # noqa: E731
    pin = data[np.unravel_index(np.argmin(near), near.shape)]
    return Stats(
        point_id=point.id,
        radius_km=radius_km,
        pixels=int(valid.size),
        water_share=share(water),
        permanent_share=share(water[water == 12]),
        seasonal_share=share(seasonal),
        median_months=float(np.median(water)) if water.size else None,
        median_seasonal_months=float(np.median(seasonal)) if seasonal.size else None,
        pin_months=int(pin) if pin <= 12 else None,
        tile=tile,
        west=bounds[0],
        south=bounds[1],
        east=bounds[2],
        north=bounds[3],
        fetched_at=fetched_at,
    )


def overlay_rgba(data: np.ndarray, alpha: int = 200) -> np.ndarray:
    rgba = np.zeros((*data.shape, 4), dtype="uint8")
    for (low, high), colour in zip(CLASSES, RAMP, strict=True):
        mask = (data >= low) & (data <= high)
        rgba[mask] = [int(colour[i : i + 2], 16) for i in (1, 3, 5)] + [alpha]
    return rgba


def write_overlay(data: np.ndarray, path: Path) -> None:
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(overlay_rgba(data), mode="RGBA").save(path, "WEBP", lossless=True)


def fetch_tile(name: str, cache: Path) -> Path:
    return download(TILES + name, cache / name)


def write_stats(rows: list[Stats], path: Path) -> None:
    import duckdb

    path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as con:
        con.execute(f"CREATE TABLE stats ({', '.join(f'{k} {v}' for k, v in COLUMNS.items())})")
        con.executemany(
            f"INSERT INTO stats VALUES ({', '.join('?' * len(COLUMNS))})",
            [tuple(r.model_dump().values()) for r in rows],
        )
        con.execute(f"COPY (SELECT * FROM stats ORDER BY radius_km) TO '{path}' (FORMAT parquet)")


def run_point(point: Point, root: Path, cache: Path, fetched_at: datetime) -> list[Stats]:
    name = tile_name(point.pin.lat, point.pin.lon)
    data, bounds = read_square(fetch_tile(name, cache), point)
    rows = [stats(data, bounds, point, r, name, fetched_at) for r in RADII_KM]
    folder = point_dir(root, point.id)
    write_stats(rows, folder / "stats.parquet")
    write_overlay(data, folder / "overlay.webp")
    return rows
