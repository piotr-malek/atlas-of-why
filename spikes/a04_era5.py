# /// script
# requires-python = ">=3.13"
# dependencies = ["httpx"]
# ///
import json
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from points import GOLD, UA

ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
VARS = ["precipitation_sum", "temperature_2m_max", "temperature_2m_min"]


def weight(days: int, n_vars: int) -> float:
    return max(1.0, days / 14) * max(1.0, n_vars / 10)  # open-meteo.com/en/pricing: fractional call counting


def main() -> None:
    client = httpx.Client(headers={"User-Agent": UA}, timeout=300)
    lat, lon = GOLD["kuttanad"]
    t0 = time.time()
    r = client.get(ARCHIVE, params={"latitude": lat, "longitude": lon, "start_date": "1991-01-01", "end_date": "2020-12-31", "daily": ",".join(VARS), "models": "era5", "timezone": "auto"})
    secs = round(time.time() - t0, 1)
    body = r.json()
    days = len(body["daily"]["time"])
    nulls = {v: sum(x is None for x in body["daily"][v]) for v in VARS}
    end = date.today()
    recent = client.get(ARCHIVE, params={"latitude": lat, "longitude": lon, "start_date": str(end - timedelta(days=90)), "end_date": str(end), "daily": ",".join(VARS), "models": "era5", "timezone": "auto"}).json()
    rp = recent["daily"]["precipitation_sum"]
    last_nonnull = max((t for t, v in zip(recent["daily"]["time"], rp) if v is not None), default=None)
    monthly = {}
    for t, p in zip(body["daily"]["time"], body["daily"]["precipitation_sum"]):
        monthly.setdefault(t[5:7], []).append(p or 0)
    normals_mm = {m: round(sum(v) / 30, 0) for m, v in sorted(monthly.items())}
    out = {
        "status": r.status_code,
        "seconds": secs,
        "response_kb": round(len(r.content) / 1024),
        "days": days,
        "nulls": nulls,
        "returned_coords": [body["latitude"], body["longitude"]],
        "normals_weight_calls": round(weight(days, len(VARS))),
        "weekly_90d_weight_calls": round(weight(91, len(VARS)), 1),
        "recent_last_nonnull_day": last_nonnull,
        "era5_lag_days": (end - date.fromisoformat(last_nonnull)).days if last_nonnull else None,
        "kuttanad_monthly_rain_normals_mm": normals_mm,
    }
    print(json.dumps(out, indent=2))
    (Path(__file__).parent / "results" / "a04.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
