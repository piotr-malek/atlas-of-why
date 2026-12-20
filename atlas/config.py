import hashlib
import json
import tomllib
from functools import cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"

Half = Literal["indian_ocean", "pacific", "inland"]
Layer = Literal["land_water", "people", "change"]


class Force(BaseModel):
    id: str
    layer: Layer
    name: str
    summary: str


class Country(BaseModel):
    iso2: str = Field(pattern=r"^[A-Z]{2}$")
    qid: str = Field(pattern=r"^Q\d+$")
    name: str
    region: str
    wikis: list[str]
    govuk_slug: str | None = None

    @property
    def advice_slug(self) -> str:
        return self.govuk_slug or "-".join(self.name.lower().replace("-", " ").split())


class Scope(BaseModel):
    bot_wikis: list[str]
    countries: list[Country]

    @property
    def iso2s(self) -> set[str]:
        return {c.iso2 for c in self.countries}


class Anchor(BaseModel):
    name: str
    at: tuple[float, float]


class SystemMatch(BaseModel):
    main_basins_of: list[Anchor] = []
    bbox: tuple[float, float, float, float] | None = None
    seas: list[str] = []
    max_km_from_coast: float | None = None
    countries_only: bool = False

    @model_validator(mode="after")
    def has_a_rule(self) -> "SystemMatch":
        if not (self.main_basins_of or self.bbox or self.seas or self.countries_only):
            raise ValueError("a system needs at least one match rule")
        return self


class System(BaseModel):
    id: str
    name: str
    countries: list[str]
    advisory_check: bool = False
    match: list[SystemMatch]

    @model_validator(mode="before")
    @classmethod
    def match_as_list(cls, data: dict) -> dict:
        if isinstance(data.get("match"), dict):
            data = {**data, "match": [data["match"]]}
        return data


class Season(BaseModel):
    id: str
    name: str
    half: Half
    theme: str
    excluded_kinds: list[str]
    systems: list[System]
    include: list[str] = Field(default_factory=list)


class Seas(BaseModel):
    halves: list[Half]
    seas: dict[str, Half]


class HydroOverride(BaseModel):
    name: str
    bbox: tuple[float, float, float, float]
    half: Half
    outlet_sea: str | None = None
    reason: str

    def contains(self, lat: float, lon: float) -> bool:
        west, south, east, north = self.bbox
        return west <= lon <= east and south <= lat <= north


class LatLon(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class Viewpoint(LatLon):
    name: str
    note: str


class Point(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    name: str
    country: str
    pin: LatLon
    river: LatLon | None = None
    aoi_km: float = 5
    water: bool = False
    viewpoints: list[Viewpoint] = Field(default_factory=list, max_length=3)

    def content_hash(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()[:16]


class FamilyRule(BaseModel):
    family: str
    domains: list[str]


class SourceFamilies(BaseModel):
    families: dict[str, dict[str, bool]]
    default: str
    rules: list[FamilyRule]

    def family_of(self, host: str) -> tuple[str, str | None]:
        host = host.lower().removeprefix("www.")
        for rule in self.rules:
            for domain in rule.domains:
                if host == domain or host.endswith("." + domain):
                    return rule.family, domain
        return self.default, None


class BriefSource(BaseModel):
    url: str
    title: str
    why: str = ""


class Gazetteer(BaseModel):
    archive_id: str
    title: str
    year: int = Field(lt=1930)


class Brief(BaseModel):
    id: str
    title: str
    countries: list[str] = []
    systems: list[str] = []
    leads: list[str] = []
    sources: list[BriefSource] = []
    gazetteers: list[Gazetteer] = []

    def applies_to(self, country: str, system_id: str | None) -> bool:
        return country in self.countries or (system_id is not None and system_id in self.systems)


def _yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text())


@cache
def settings() -> dict:
    return tomllib.loads((CONFIG / "settings.toml").read_text())


@cache
def source_titles() -> dict:
    return _yaml(CONFIG / "source_titles.yaml")


@cache
def forces() -> list[Force]:
    return [Force(**f) for f in _yaml(CONFIG / "forces.yaml")["forces"]]


@cache
def scope() -> Scope:
    return Scope(**_yaml(CONFIG / "scope.yaml"))


@cache
def season(season_id: str) -> Season:
    return Season(**_yaml(CONFIG / "seasons" / f"{season_id}.yaml"))


def season_ids() -> list[str]:
    return sorted(p.stem for p in (CONFIG / "seasons").glob("*.yaml"))


@cache
def seas() -> Seas:
    return Seas(**_yaml(CONFIG / "seas.yaml"))


@cache
def hydro_overrides() -> list[HydroOverride]:
    return [HydroOverride(**o) for o in _yaml(CONFIG / "hydro_overrides.yaml")["overrides"]]


@cache
def source_families() -> SourceFamilies:
    return SourceFamilies(**_yaml(CONFIG / "source_families.yaml"))


class PlaceKinds(BaseModel):
    excluded: list[str]
    kinds: dict[str, list[str]]

    def kind_of(self, p31: list[str]) -> str:
        for kind, qids in self.kinds.items():
            if set(p31) & set(qids):
                return kind
        return "other"


def place_kinds() -> PlaceKinds:
    path = ROOT / "config" / "place_kinds.yaml"
    if not path.exists():
        return PlaceKinds(excluded=[], kinds={})
    return PlaceKinds.model_validate(_yaml(path))


def briefs() -> list[Brief]:
    return [Brief(**json.loads(p.read_text())) for p in sorted((CONFIG / "briefs").glob("*.json"))]


def points() -> list[Point]:
    return [Point(**p) for p in _yaml(CONFIG / "points.yaml")["points"]]


def check() -> list[str]:
    problems = []
    ids = [f.id for f in forces()]
    if len(ids) != len(set(ids)):
        problems.append("forces: duplicate ids")
    countries = scope().iso2s
    sea_names = set(seas().seas)
    families = source_families()
    for rule in families.rules:
        if rule.family not in families.families:
            problems.append(f"source_families: rule uses unknown family {rule.family}")
    point_ids = [p.id for p in points()]
    if len(point_ids) != len(set(point_ids)):
        problems.append("points: duplicate ids")
    for p in points():
        if p.country not in countries:
            problems.append(f"points/{p.id}: country {p.country} is not in scope")
    for sid in season_ids():
        s = season(sid)
        for system in s.systems:
            for c in system.countries:
                if c not in countries:
                    problems.append(f"{sid}/{system.id}: country {c} is not in scope")
            for sea in (sea for block in system.match for sea in block.seas):
                if sea not in sea_names:
                    problems.append(f"{sid}/{system.id}: sea {sea} is not in seas.yaml")
                elif seas().seas[sea] != s.half:
                    problems.append(f"{sid}/{system.id}: sea {sea} is in another half")
    for brief in briefs():
        for c in brief.countries:
            if c not in countries:
                problems.append(f"briefs/{brief.id}: country {c} is not in scope")
    return problems
