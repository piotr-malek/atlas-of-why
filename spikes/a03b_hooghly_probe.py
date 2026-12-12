# /// script
# requires-python = ">=3.13"
# dependencies = ["httpx"]
# ///
import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from points import UA

client = httpx.Client(headers={"User-Agent": UA}, timeout=120)
rows = []
for i in range(6):
    for j in range(6):
        lat, lon = round(22.40 + 0.08 * i, 3), round(88.20 + 0.05 * j, 3)
        b = client.get("https://flood-api.open-meteo.com/v1/flood", params={"latitude": lat, "longitude": lon, "daily": "river_discharge", "start_date": "2019-01-01", "end_date": "2019-12-31"}).json()
        q = [v for v in b["daily"]["river_discharge"] if v is not None]
        rows.append({"asked": [lat, lon], "returned": [b["latitude"], b["longitude"]], "mean_2019_cms": round(sum(q) / len(q), 1)})
rows.sort(key=lambda r: -r["mean_2019_cms"])
print(json.dumps(rows[:10], indent=1))
(Path(__file__).parent / "results" / "a03b.json").write_text(json.dumps(rows, indent=1))
