# /// script
# requires-python = ">=3.13"
# dependencies = ["httpx", "geopandas", "pyogrio", "shapely"]
# ///
import json
import random
import sys
import zipfile
from pathlib import Path

import geopandas as gpd
import httpx
from shapely.geometry import Point

sys.path.insert(0, str(Path(__file__).parent))
from points import GOLD, UA

ZIP_URL = "https://data.hydrosheds.org/file/hydrobasins/standard/hybas_as_lev12_v1c.zip"
CACHE = Path(__file__).parent / "cache" / "hydrosheds"


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    zpath = CACHE / "hybas_as_lev12_v1c.zip"
    if not zpath.exists():
        with httpx.stream("GET", ZIP_URL, headers={"User-Agent": UA}, timeout=600, follow_redirects=True) as r:
            with zpath.open("wb") as f:
                for chunk in r.iter_bytes():
                    f.write(chunk)
    with zipfile.ZipFile(zpath) as z:
        shp = next(n for n in z.namelist() if n.endswith(".shp"))
        if not (CACHE / shp).exists():
            z.extractall(CACHE)
    basins = gpd.read_file(CACHE / shp)
    table = basins.drop(columns="geometry").set_index("HYBAS_ID")
    next_down = table["NEXT_DOWN"].to_dict()

    def outlet(hid: int) -> int:
        seen = 0
        while next_down.get(hid, 0) != 0 and seen < 10000:
            hid = next_down[hid]
            seen += 1
        return hid

    random.seed(1)
    sample = random.sample(list(table.index), 200)
    agree = sum(bool(outlet(h) == table.at[h, "MAIN_BAS"]) for h in sample)
    points = {}
    for slug, (lat, lon) in GOLD.items():
        hit = basins[basins.contains(Point(lon, lat))]
        if len(hit):
            row = hit.iloc[0]
            points[slug] = {"HYBAS_ID": int(row.HYBAS_ID), "MAIN_BAS": int(row.MAIN_BAS), "ENDO": int(row.ENDO), "COAST": int(row.COAST), "walk_agrees": bool(outlet(int(row.HYBAS_ID)) == int(row.MAIN_BAS)), "UP_AREA_km2": float(row.UP_AREA)}
        else:
            points[slug] = None
    out = {
        "rows": len(basins),
        "columns": list(table.columns),
        "endo_counts": {int(k): int(v) for k, v in table["ENDO"].value_counts().items()},
        "sample_size": len(sample),
        "main_bas_equals_next_down_walk": agree,
        "points": points,
    }
    print(json.dumps(out, indent=2))
    (Path(__file__).parent / "results" / "a05.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
