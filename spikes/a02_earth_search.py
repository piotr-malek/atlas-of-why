# /// script
# requires-python = ">=3.13"
# dependencies = ["pystac-client", "rasterio", "numpy", "pyproj"]
# ///
import json
import sys
import time
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from pystac_client import Client
from rasterio.windows import from_bounds

sys.path.insert(0, str(Path(__file__).parent))
from points import GOLD

STAC = "https://earth-search.aws.element84.com/v1"
SCL_CLEAR = {4, 5, 6, 7, 11}  # vegetation, bare, water, unclassified, snow (ESA SCL codes)


def read_window(href: str, lat: float, lon: float, half_m: float) -> np.ndarray:
    with rasterio.open(href) as src:
        x, y = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True).transform(lon, lat)
        win = from_bounds(x - half_m, y - half_m, x + half_m, y + half_m, src.transform)
        return src.read(1, window=win)


def main() -> None:
    catalog = Client.open(STAC)
    collections = [c.id for c in catalog.get_collections()]
    out = {"has_sentinel_2_l2a": "sentinel-2-l2a" in collections, "points": {}}
    for slug, (lat, lon) in GOLD.items():
        d = 2.5 / 111
        search = catalog.search(
            collections=["sentinel-2-l2a"],
            bbox=[lon - d, lat - d, lon + d, lat + d],
            datetime="2026-10-01/2026-12-12",
            query={"eo:cloud_cover": {"lt": 60}},
            sortby=[{"field": "properties.datetime", "direction": "desc"}],
            max_items=10,
        )
        items = list(search.items())
        if not items:
            out["points"][slug] = {"items": 0}
            continue
        item = items[0]
        t0 = time.time()
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", AWS_NO_SIGN_REQUEST="YES"):
            green = read_window(item.assets["green"].href, lat, lon, 2500)
            nir = read_window(item.assets["nir"].href, lat, lon, 2500)
            swir = read_window(item.assets["swir16"].href, lat, lon, 2500)
            scl = read_window(item.assets["scl"].href, lat, lon, 2500)
        secs = round(time.time() - t0, 1)
        h, w = min(swir.shape[0], scl.shape[0]), min(swir.shape[1], scl.shape[1])
        swir, scl = swir[:h, :w].astype(float), scl[:h, :w]
        clear = np.isin(scl, list(SCL_CLEAR))
        g20 = green[::2, ::2][:h, :w].astype(float)
        mndwi = (g20 - swir) / np.maximum(g20 + swir, 1)
        out["points"][slug] = {
            "items_found": len(items),
            "latest": item.id,
            "datetime": item.properties["datetime"],
            "scene_cloud_cover": item.properties.get("eo:cloud_cover"),
            "asset_keys": sorted(item.assets),
            "green_href": item.assets["green"].href,
            "shapes": {"green": green.shape, "nir": nir.shape, "swir16": swir.shape, "scl": scl.shape},
            "read_seconds": secs,
            "aoi_clear_share": round(float(clear.mean()), 3),
            "water_fraction_mndwi_gt0_of_clear": round(float((mndwi[clear] > 0).mean()), 3) if clear.any() else None,
        }
    print(json.dumps(out, indent=2, default=str))
    (Path(__file__).parent / "results" / "a02.json").write_text(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
