# /// script
# requires-python = ">=3.13"
# dependencies = ["httpx", "rasterio", "numpy"]
# ///
import json
import re
import sys
from pathlib import Path

import httpx
import numpy as np
import rasterio
from rasterio.windows import from_bounds

sys.path.insert(0, str(Path(__file__).parent))
from points import GOLD, UA

BASE = "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GSWE/Aggregated/LATEST/seasonality/tiles/"
CACHE = Path(__file__).parent / "cache" / "jrc"
TILE_PX = 40000
PX_DEG = 0.00025


def tile_name(lat: float, lon: float) -> str:
    row = int((80 - lat) / PX_DEG) // TILE_PX * TILE_PX  # JRC GSW grid starts at 180W 80N
    col = int((lon + 180) / PX_DEG) // TILE_PX * TILE_PX
    return f"seasonality-{row:010d}-{col:010d}.tif"


def main() -> None:
    client = httpx.Client(headers={"User-Agent": UA}, timeout=300, follow_redirects=True)
    listing = client.get(BASE).text
    sizes = dict(re.findall(r'href="(seasonality-\d+-\d+\.tif)".*?<td align="right">[^<]*</td><td align="right">\s*([^<]*)</td>', listing))
    CACHE.mkdir(parents=True, exist_ok=True)
    out = {"tiles_in_index": len(sizes), "points": {}}
    for slug, (lat, lon) in GOLD.items():
        name = tile_name(lat, lon)
        path = CACHE / name
        if not path.exists():
            path.write_bytes(client.get(BASE + name).content)
        with rasterio.open(path) as src:
            inside = src.bounds.left <= lon <= src.bounds.right and src.bounds.bottom <= lat <= src.bounds.top
            stats = {}
            for radius_km in (0.5, 2):
                d = radius_km / 111
                win = from_bounds(lon - d, lat - d, lon + d, lat + d, src.transform)
                arr = src.read(1, window=win)
                water = arr[(arr >= 1) & (arr <= 12)]
                stats[f"{radius_km}km"] = {
                    "pixels": int(arr.size),
                    "water_share": round(water.size / arr.size, 3),
                    "median_months_where_water": float(np.median(water)) if water.size else None,
                    "values_seen": sorted(int(v) for v in np.unique(arr))[:20],
                }
            out["points"][slug] = {
                "tile": name,
                "listed_size": sizes.get(name),
                "bytes": path.stat().st_size,
                "crs": str(src.crs),
                "bounds": [round(b, 4) for b in src.bounds],
                "point_inside_tile": inside,
                "dtype": src.dtypes[0],
                "nodata": src.nodata,
                "stats": stats,
            }
    print(json.dumps(out, indent=2))
    (Path(__file__).parent / "results" / "a01.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
