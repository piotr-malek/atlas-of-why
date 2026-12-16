import math
import unicodedata
import zipfile
from dataclasses import dataclass, replace
from functools import cache, cached_property
from pathlib import Path

import httpx

from atlas import config

REGIONS = ["as", "au", "eu"]  # HydroSHEDS files Java and eastward under au, and Balochistan under eu
SOURCES = {
    **{
        f"basins_{r}": f"https://data.hydrosheds.org/file/hydrobasins/standard/hybas_{r}_lev12_v1c.zip" for r in REGIONS
    },
    **{f"rivers_{r}": f"https://data.hydrosheds.org/file/HydroRIVERS/HydroRIVERS_v10_{r}_shp.zip" for r in REGIONS},
    "marine": "https://naciscdn.org/naturalearth/10m/physical/ne_10m_geography_marine_polys.zip",
}
FILES = {"basins": "basins.parquet", "rivers": "rivers.parquet", "marine": "marine.parquet"}
BASIN_COLUMNS = ["HYBAS_ID", "NEXT_DOWN", "MAIN_BAS", "ENDO", "COAST", "SUB_AREA", "UP_AREA"]
RIVER_COLUMNS = ["HYRIV_ID", "MAIN_RIV", "UPLAND_SKM", "DIS_AV_CMS", "ORD_STRA", "HYBAS_L12"]
ATTRIBUTION = "HydroSHEDS (Lehner and Grill 2013); Natural Earth"


def norm(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return " ".join(plain.casefold().split())


@cache
def sea_halves() -> dict[str, str]:
    return {norm(name): half for name, half in config.seas().seas.items()}


def download(url: str, dest: Path) -> Path:
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    headers = {"User-Agent": config.settings()["http"]["user_agent"]}
    with httpx.stream("GET", url, headers=headers, timeout=600, follow_redirects=True) as response:
        response.raise_for_status()
        with tmp.open("wb") as out:
            for chunk in response.iter_bytes(1 << 20):
                out.write(chunk)
    tmp.replace(dest)
    return dest


def shapefile_in(archive: Path) -> str:
    with zipfile.ZipFile(archive) as z:
        inner = next(name for name in z.namelist() if name.endswith(".shp"))
    return f"zip://{archive}!{inner}"


def build(cache_dir: Path, out: Path) -> dict[str, int]:
    import geopandas as gpd
    import pandas as pd

    west, south, east, north = config.settings()["hydro"]["bbox"]
    min_discharge = config.settings()["hydro"]["river_min_discharge_cms"]
    out.mkdir(parents=True, exist_ok=True)
    zips = {key: download(url, cache_dir / url.rsplit("/", 1)[1]) for key, url in SOURCES.items()}

    basins = pd.concat(
        [gpd.read_file(shapefile_in(zips[f"basins_{r}"])).cx[west:east, south:north] for r in REGIONS],
        ignore_index=True,
    )[[*BASIN_COLUMNS, "geometry"]]
    basins.to_parquet(out / FILES["basins"], compression="zstd")

    rivers = pd.concat(
        [
            gpd.read_file(
                shapefile_in(zips[f"rivers_{r}"]), where=f"DIS_AV_CMS >= {min_discharge}", columns=RIVER_COLUMNS
            ).cx[west:east, south:north]
            for r in REGIONS
        ],
        ignore_index=True,
    )[[*RIVER_COLUMNS, "geometry"]]
    rivers.to_parquet(out / FILES["rivers"], compression="zstd")

    marine = gpd.read_file(shapefile_in(zips["marine"])).cx[west - 30 : east + 30, south - 30 : north + 10]
    marine = marine[marine["name"].notna()][["name", "featurecla", "wikidataid", "geometry"]]
    marine.to_parquet(out / FILES["marine"], compression="zstd")
    return {"basins": len(basins), "rivers": len(rivers), "marine": len(marine)}


@dataclass(frozen=True)
class Place:
    basin_id: int | None
    main_basin_id: int | None
    endo: int | None
    coast: int | None
    outlet_sea: str | None
    nearest_sea: str | None
    km_to_sea: float | None
    half: str | None
    override: str | None = None


@dataclass(frozen=True)
class Reach:
    reach_id: int
    discharge_cms: float
    km: float


class Hydro:
    def __init__(self, folder: Path):
        self.folder = folder
        self.outlet_seas: dict[int, str] = {}

    @cached_property
    def basins(self):
        import geopandas as gpd

        frame = gpd.read_parquet(self.folder / FILES["basins"])
        _ = frame.sindex
        return frame

    @cached_property
    def basin_by_id(self):
        return self.basins.set_index("HYBAS_ID")

    @cached_property
    def marine(self):
        import geopandas as gpd

        frame = gpd.read_parquet(self.folder / FILES["marine"])
        frame = frame[frame["name"].map(norm).isin(sea_halves())].reset_index(drop=True)
        _ = frame.sindex
        return frame

    @cached_property
    def rivers(self):
        import geopandas as gpd

        frame = gpd.read_parquet(self.folder / FILES["rivers"])
        _ = frame.sindex
        return frame

    def largest_reach(self, lat: float, lon: float) -> Reach | None:
        import geopandas as gpd
        from shapely.geometry import Point as ShapelyPoint

        radius_km = config.settings()["hydro"]["river_reach_radius_km"]
        pad = radius_km / 100
        candidates = self.rivers.cx[lon - pad : lon + pad, lat - pad : lat + pad]
        if candidates.empty:
            return None
        aeqd = f"+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m"
        target = gpd.GeoSeries([ShapelyPoint(lon, lat)], crs="EPSG:4326").to_crs(aeqd).iloc[0]
        km = candidates.to_crs(aeqd).distance(target) / 1000
        near = candidates[km <= radius_km]
        if near.empty:
            return None
        best = near["DIS_AV_CMS"].idxmax()
        return Reach(int(near.loc[best, "HYRIV_ID"]), float(near.loc[best, "DIS_AV_CMS"]), round(float(km[best]), 2))

    def _nearest_sea(self, geometry, lon: float, lat: float) -> tuple[str, float]:
        import shapely
        from shapely.ops import nearest_points

        seas = self.marine.geometry.values
        best: tuple[float, int] | None = None
        for i in shapely.distance(seas, geometry).argsort()[:3]:
            here, there = nearest_points(geometry, seas[i])
            km = great_circle_km(here.y, here.x, there.y, there.x)
            if best is None or km < best[0]:
                best = (km, int(i))
        assert best is not None
        return str(self.marine.loc[best[1], "name"]), best[0]

    def _outlet_sea(self, main_basin_id: int) -> str:
        if main_basin_id not in self.outlet_seas:
            outlet = self.basin_by_id.loc[main_basin_id, "geometry"]
            centre = outlet.representative_point()
            self.outlet_seas[main_basin_id] = self._nearest_sea(outlet, centre.x, centre.y)[0]
        return self.outlet_seas[main_basin_id]

    def locate(self, lat: float, lon: float) -> Place:
        place = self._locate(lat, lon)
        for rule in config.hydro_overrides():
            if rule.contains(lat, lon):
                outlet = rule.outlet_sea or (None if rule.half == "inland" else place.outlet_sea)
                return replace(place, half=rule.half, outlet_sea=outlet, override=rule.name)
        return place

    def _locate(self, lat: float, lon: float) -> Place:
        from shapely.geometry import Point as ShapelyPoint

        point = ShapelyPoint(lon, lat)
        hits = self.basins.iloc[self.basins.sindex.query(point, predicate="intersects")]
        nearest_sea, km = self._nearest_sea(point, lon, lat)
        if hits.empty:
            return Place(None, None, None, None, nearest_sea, nearest_sea, km, sea_halves()[norm(nearest_sea)])
        basin = hits.iloc[0]
        basin_id, main_id = int(basin["HYBAS_ID"]), int(basin["MAIN_BAS"])
        endo, coast = int(basin["ENDO"]), int(basin["COAST"])
        if endo in (1, 2):
            return Place(basin_id, main_id, endo, coast, None, nearest_sea, km, "inland")
        outlet_sea = nearest_sea if coast == 1 else self._outlet_sea(main_id)
        return Place(basin_id, main_id, endo, coast, outlet_sea, nearest_sea, km, sea_halves()[norm(outlet_sea)])


def great_circle_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def resolve_anchors(season: config.Season, hydro: Hydro) -> dict[str, set[int]]:
    anchors = {}
    for system in season.systems:
        found = {hydro.locate(a.at[0], a.at[1]).main_basin_id for block in system.match for a in block.main_basins_of}
        if found - {None}:
            anchors[system.id] = found - {None}
    return anchors


def block_matches(rule: config.SystemMatch, place: Place, lat: float, lon: float, anchors: set[int]) -> bool:
    seas = {norm(n) for n in rule.seas}
    checks = []
    if rule.main_basins_of:
        checks.append(place.main_basin_id in anchors)
    if rule.bbox:
        west, south, east, north = rule.bbox
        checks.append(west <= lon <= east and south <= lat <= north)
    if rule.seas and rule.max_km_from_coast is not None:
        checks.append(
            place.nearest_sea is not None
            and norm(place.nearest_sea) in seas
            and (place.km_to_sea or 0) <= rule.max_km_from_coast
        )
    elif rule.seas:
        checks.append(place.outlet_sea is not None and norm(place.outlet_sea) in seas)
    if rule.countries_only:
        checks.append(True)
    return bool(checks) and all(checks)


def systems_for(
    place: Place, lat: float, lon: float, country: str, season: config.Season, anchors: dict[str, set[int]]
) -> list[str]:
    return [
        system.id
        for system in season.systems
        if country in system.countries
        and any(block_matches(rule, place, lat, lon, anchors.get(system.id, set())) for rule in system.match)
    ]
