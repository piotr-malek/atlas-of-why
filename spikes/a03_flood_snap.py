# /// script
# requires-python = ">=3.13"
# dependencies = ["httpx", "geopandas", "pyogrio", "shapely"]
# ///
import json
import math
import sys
import zipfile
from datetime import date, timedelta
from pathlib import Path

import geopandas as gpd
import httpx
from shapely.geometry import Point

sys.path.insert(0, str(Path(__file__).parent))
from points import RIVER, UA

FLOOD = "https://flood-api.open-meteo.com/v1/flood"
RIVERS_ZIP = "https://data.hydrosheds.org/file/HydroRIVERS/HydroRIVERS_v10_as_shp.zip"
CACHE = Path(__file__).parent / "cache" / "hydrosheds"


def km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))


def rivers_shp() -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    zpath = CACHE / "HydroRIVERS_v10_as_shp.zip"
    if not zpath.exists():
        with httpx.stream("GET", RIVERS_ZIP, headers={"User-Agent": UA}, timeout=600, follow_redirects=True) as r:
            with zpath.open("wb") as f:
                for chunk in r.iter_bytes():
                    f.write(chunk)
    with zipfile.ZipFile(zpath) as z:
        shp = next(n for n in z.namelist() if n.endswith(".shp"))
        if not (CACHE / shp).exists():
            z.extractall(CACHE)
    return CACHE / shp


def main() -> None:
    client = httpx.Client(headers={"User-Agent": UA}, timeout=120)
    shp = rivers_shp()
    today = date.today()
    out = {}
    for slug, (lat, lon) in RIVER.items():
        hist = client.get(FLOOD, params={"latitude": lat, "longitude": lon, "daily": "river_discharge", "start_date": "2011-01-01", "end_date": "2020-12-31"}).json()
        q = [v for v in hist["daily"]["river_discharge"] if v is not None]
        recent = client.get(FLOOD, params={"latitude": lat, "longitude": lon, "daily": "river_discharge", "start_date": str(today - timedelta(days=60)), "end_date": str(today + timedelta(days=30))}).json()
        rq = recent["daily"]["river_discharge"]
        rdays = recent["daily"]["time"]
        probe = client.get(FLOOD, params={"latitude": lat, "longitude": lon, "daily": "river_discharge", "start_date": "2022-01-01", "end_date": str(today)}).json()
        gaps = [t for t, v in zip(probe["daily"]["time"], probe["daily"]["river_discharge"]) if v is None]
        rlat, rlon = hist["latitude"], hist["longitude"]
        d = 0.06
        reaches = gpd.read_file(shp, bbox=(rlon - d, rlat - d, rlon + d, rlat + d))
        reaches = reaches[reaches.distance(Point(rlon, rlat)) < 0.045]
        biggest = reaches.sort_values("DIS_AV_CMS", ascending=False).head(1)
        hr_mean = float(biggest["DIS_AV_CMS"].iloc[0]) if len(biggest) else None
        glofas_mean = sum(q) / len(q) if q else None
        ratio = glofas_mean / hr_mean if glofas_mean and hr_mean else None
        out[slug] = {
            "asked": [lat, lon],
            "returned": [rlat, rlon],
            "snap_km": round(km(lat, lon, rlat, rlon), 2),
            "glofas_mean_2011_2020_cms": round(glofas_mean, 1) if glofas_mean else None,
            "hydrorivers_biggest_reach_within_5km_cms": hr_mean,
            "hydrorivers_reaches_within_5km": len(reaches),
            "ratio_glofas_over_hydrorivers": round(ratio, 2) if ratio else None,
            "within_3x": bool(ratio and 1 / 3 <= ratio <= 3),
            "recent_window": [rdays[0], rdays[-1]],
            "recent_nonnull_days": sum(v is not None for v in rq),
            "recent_total_days": len(rq),
            "since_2022_null_days": len(gaps),
            "since_2022_first_null": gaps[0] if gaps else None,
            "since_2022_last_null": gaps[-1] if gaps else None,
        }
    print(json.dumps(out, indent=2))
    (Path(__file__).parent / "results" / "a03.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
