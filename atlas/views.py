"""Satellite photos chosen by hand for the stories: a fixed scene, framed on what the story is about."""

import json
from pathlib import Path

import numpy as np

from atlas import space

PANELS = Path("site/src/panels.json")
OUT = Path("site/public/views")
WIDTH_PX = 1280
QUALITY = 72


def scene_href(scene_id: str) -> str:
    _, tile, day, _, _ = scene_id.split("_")
    folder = f"{int(tile[:-3])}/{tile[-3]}/{tile[-2:]}/{day[:4]}/{int(day[4:6])}"
    return f"https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/{folder}/{scene_id}/TCI.tif"


def read_view(href: str, lat: float, lon: float, km: tuple[float, float]) -> np.ndarray:
    import rasterio
    from pyproj import Transformer
    from rasterio.enums import Resampling
    from rasterio.windows import from_bounds

    half_w, half_h = km[0] * 500, km[1] * 500
    shape = (3, round(WIDTH_PX * km[1] / km[0]), WIDTH_PX)
    with space._gdal_env(), rasterio.open(href) as src:
        x, y = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True).transform(lon, lat)
        window = from_bounds(x - half_w, y - half_h, x + half_w, y + half_h, src.transform)
        inside = (
            window.col_off >= 0
            and window.row_off >= 0
            and window.col_off + window.width <= src.width
            and window.row_off + window.height <= src.height
        )
        if not inside:
            raise ValueError(f"the frame reaches outside the scene {href.split('/')[-2]}")
        return src.read([1, 2, 3], window=window, out_shape=shape, resampling=Resampling.cubic)


def make(slugs: list[str]) -> list[Path]:
    panels = json.loads(PANELS.read_text())
    written = []
    for slug in slugs or panels:
        for panel in panels[slug]:
            if panel["kind"] != "view":
                continue
            path = OUT / panel["file"]
            rgb = read_view(scene_href(panel["scene"]), panel["lat"], panel["lon"], tuple(panel["km"]))
            space.write_webp(rgb, path, QUALITY)
            written.append(path)
    return written
