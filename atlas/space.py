import math
from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import date, datetime
from pathlib import Path

import duckdb
import numpy as np
from pydantic import BaseModel, ConfigDict

from atlas import config
from atlas.config import Point
from atlas.http import Http

STAC_SEARCH = "https://earth-search.aws.element84.com/v1/search"
COLLECTION = "sentinel-2-l2a"
SCL_CLEAR = (4, 5, 6, 7, 11)  # ESA L2A scene classes: vegetation, bare soil, water, unclassified, snow
ANALYSIS_M = 20
IMAGE_M = 10
ATTRIBUTION = "Contains modified Copernicus Sentinel data"


class Scene(BaseModel):
    model_config = ConfigDict(frozen=True)

    scene_id: str
    datetime: datetime
    cloud_cover: float
    green: str
    swir16: str
    scl: str
    visual: str

    @property
    def month(self) -> date:
        return self.datetime.date().replace(day=1)


class SceneRow(BaseModel):
    point_id: str
    scene_id: str
    datetime: datetime
    scene_cloud_cover: float
    aoi_clear_share: float
    water_fraction: float | None
    usable: bool
    visual_href: str
    fetched_at: datetime


COLUMNS = {
    "point_id": "VARCHAR",
    "scene_id": "VARCHAR",
    "datetime": "TIMESTAMP WITH TIME ZONE",
    "scene_cloud_cover": "DOUBLE",
    "aoi_clear_share": "DOUBLE",
    "water_fraction": "DOUBLE",
    "usable": "BOOLEAN",
    "visual_href": "VARCHAR",
    "fetched_at": "TIMESTAMP WITH TIME ZONE",
}


def settings() -> dict:
    return config.settings()["space"]


def scenes_path(root: Path, point_id: str) -> Path:
    return root / "raw" / "s2" / f"point={point_id}" / "scenes.parquet"


def bbox(point: Point) -> list[float]:
    half_km = point.aoi_km / 2
    dlat = half_km / 111.32
    dlon = half_km / (111.32 * math.cos(math.radians(point.pin.lat)))
    return [point.pin.lon - dlon, point.pin.lat - dlat, point.pin.lon + dlon, point.pin.lat + dlat]


def parse_items(features: list[dict]) -> list[Scene]:
    scenes = []
    for item in features:
        assets = item["assets"]
        scenes.append(
            Scene(
                scene_id=item["id"],
                datetime=item["properties"]["datetime"],
                cloud_cover=item["properties"].get("eo:cloud_cover", 100.0),
                **{key: assets[key]["href"] for key in ("green", "swir16", "scl", "visual")},
            )
        )
    return scenes


def search(http: Http, point: Point, start: date, end: date, max_cloud: float) -> list[Scene]:
    body: dict | None = {
        "collections": [COLLECTION],
        "bbox": bbox(point),
        "datetime": f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z",
        "query": {"eo:cloud_cover": {"lt": max_cloud}},
        "sortby": [{"field": "properties.datetime", "direction": "desc"}],
        "limit": 100,
    }
    scenes: dict[str, Scene] = {}
    while body is not None:
        response = http.post(STAC_SEARCH, json_body=body, cache=False)
        response.raise_for_status()
        page = response.json()
        scenes.update((s.scene_id, s) for s in parse_items(page["features"]))
        following = next((link for link in page.get("links", []) if link.get("rel") == "next"), None)
        if following is None or not page["features"]:
            body = None
        elif following.get("merge"):
            body = {**body, **following.get("body", {})}
        else:
            body = following.get("body")
    return sorted(scenes.values(), key=lambda s: s.datetime, reverse=True)


def clear_share(scl: np.ndarray) -> float:
    return float(np.isin(scl, SCL_CLEAR).mean()) if scl.size else 0.0


def water_fraction(green: np.ndarray, swir: np.ndarray, scl: np.ndarray) -> float | None:
    clear = np.isin(scl, SCL_CLEAR)
    if not clear.any():
        return None
    g = green.astype("float64")
    s = swir.astype("float64")
    mndwi = (g - s) / np.maximum(g + s, 1.0)
    return float((mndwi[clear] > 0).mean())


def size_px(point: Point, metres: int) -> int:
    return round(point.aoi_km * 1000 / metres)


def _gdal_env():
    import rasterio

    return rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
        GDAL_HTTP_MAX_RETRY="4",
        GDAL_HTTP_RETRY_DELAY="2",
        GDAL_HTTP_USERAGENT=config.settings()["http"]["user_agent"],
    )


def _read(href: str, point: Point, metres: int, bands: int | list[int], nearest: bool) -> np.ndarray:
    import rasterio
    from pyproj import Transformer
    from rasterio.enums import Resampling
    from rasterio.windows import from_bounds

    n = size_px(point, metres)
    half = point.aoi_km * 500
    with rasterio.open(href) as src:
        x, y = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True).transform(point.pin.lon, point.pin.lat)
        window = from_bounds(x - half, y - half, x + half, y + half, src.transform)
        inside = (
            window.col_off >= 0
            and window.row_off >= 0
            and window.col_off + window.width <= src.width
            and window.row_off + window.height <= src.height
        )
        shape = (n, n) if isinstance(bands, int) else (len(bands), n, n)
        return src.read(
            bands,
            window=window,
            out_shape=shape,
            resampling=Resampling.nearest if nearest else Resampling.average,
            boundless=not inside,
            fill_value=0,
        )


def read_bands(scene: Scene, point: Point) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    with _gdal_env():
        return (
            _read(scene.green, point, ANALYSIS_M, 1, nearest=False),
            _read(scene.swir16, point, ANALYSIS_M, 1, nearest=False),
            _read(scene.scl, point, ANALYSIS_M, 1, nearest=True),
        )


def read_visual(href: str, point: Point) -> np.ndarray:
    with _gdal_env():
        return _read(href, point, IMAGE_M, [1, 2, 3], nearest=False)


def stretch(rgb: np.ndarray) -> np.ndarray:
    data = rgb.astype("float64")
    valid = data[:, data.sum(axis=0) > 0]
    if valid.size == 0:
        return rgb.astype("uint8")
    lo, hi = np.percentile(valid, 1), np.percentile(valid, 99)
    scaled = np.clip((data - lo) / max(hi - lo, 1.0), 0, 1) ** 0.85
    return (scaled * 255).round().astype("uint8")


def write_webp(rgb: np.ndarray, path: Path, quality: int) -> None:
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.moveaxis(stretch(rgb), 0, -1), mode="RGB").save(path, "WEBP", quality=quality, method=6)


Reader = Callable[[Scene, Point], tuple[np.ndarray, np.ndarray, np.ndarray]]


def evaluate(scene: Scene, point: Point, fetched_at: datetime, reader: Reader = read_bands) -> SceneRow:
    green, swir, scl = reader(scene, point)
    share = clear_share(scl)
    return SceneRow(
        point_id=point.id,
        scene_id=scene.scene_id,
        datetime=scene.datetime,
        scene_cloud_cover=scene.cloud_cover,
        aoi_clear_share=round(share, 4),
        water_fraction=None if (w := water_fraction(green, swir, scl)) is None else round(w, 4),
        usable=share >= settings()["min_clear_share"],
        visual_href=scene.visual,
        fetched_at=fetched_at,
    )


def backfill_candidates(scenes: Iterable[Scene], rows: list[SceneRow], per_month: int) -> list[list[Scene]]:
    seen = {r.scene_id for r in rows}
    done_months = {r.datetime.date().replace(day=1) for r in rows if r.usable}
    tried: dict[date, int] = defaultdict(int)
    for r in rows:
        tried[r.datetime.date().replace(day=1)] += 1
    by_month: dict[date, list[Scene]] = defaultdict(list)
    for scene in scenes:
        if scene.month not in done_months and scene.scene_id not in seen:
            by_month[scene.month].append(scene)
    plan = []
    for month in sorted(by_month, reverse=True):
        budget = per_month - tried[month]
        if budget > 0:
            plan.append(sorted(by_month[month], key=lambda s: (s.cloud_cover, s.scene_id))[:budget])
    return plan


def read_rows(path: Path) -> list[SceneRow]:
    if not path.exists():
        return []
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    rel = con.sql(f"SELECT * FROM read_parquet('{path}')")
    return [SceneRow(**dict(zip(rel.columns, row, strict=True))) for row in rel.fetchall()]


def write_rows(rows: list[SceneRow], path: Path) -> None:
    latest = {}
    for row in sorted(rows, key=lambda r: r.fetched_at):
        latest[row.scene_id] = row
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    con = duckdb.connect()
    con.execute(f"CREATE TABLE scenes ({', '.join(f'{k} {v}' for k, v in COLUMNS.items())})")
    con.executemany(
        f"INSERT INTO scenes VALUES ({', '.join('?' * len(COLUMNS))})",
        [tuple(r.model_dump().values()) for r in latest.values()],
    )
    con.execute(f"COPY (SELECT * FROM scenes ORDER BY datetime, scene_id) TO '{tmp}' (FORMAT parquet)")
    tmp.replace(path)


def latest_usable(rows: list[SceneRow]) -> SceneRow | None:
    usable = [r for r in rows if r.usable]
    return max(usable, key=lambda r: (r.datetime, r.aoi_clear_share)) if usable else None


def photo_row(rows: list[SceneRow]) -> SceneRow | None:
    clear = [r for r in rows if r.aoi_clear_share >= settings()["photo_clear_share"]]
    if clear:
        return max(clear, key=lambda r: r.datetime)
    usable = [r for r in rows if r.usable]
    return max(usable, key=lambda r: (r.aoi_clear_share, r.datetime)) if usable else None


def image_name(row: SceneRow) -> str:
    return f"{row.point_id}_{row.datetime:%Y%m%d}.webp"
