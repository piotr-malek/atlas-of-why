import json
import os
import shutil
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Annotated

import typer

from atlas import __version__, alerts, config, databranch, freshness, hydro, notify, pointstate, seasonality, space
from atlas.contracts.era5 import RECENT_DAYS, SEASON_DAYS, point_dir
from atlas.http import Http

app = typer.Typer(help="Atlas of Why: data jobs run by GitHub Actions.", no_args_is_help=True)

Root = Annotated[Path, typer.Option(help="Checkout of the data branch.")]


def notice(title: str, message: str) -> None:
    typer.echo(f"::notice title={title}::{message}")


def set_output(name: str, value: str) -> None:
    if path := os.environ.get("GITHUB_OUTPUT"):
        with open(path, "a") as out:
            out.write(f"{name}={value}\n")


@app.command()
def version() -> None:
    """Print the package version."""
    typer.echo(__version__)


@app.command()
def publish(
    root: Root,
    path: Annotated[list[str], typer.Option(help="Path inside the data branch this job owns; repeatable.")],
    message: Annotated[str, typer.Option()],
) -> None:
    """Commit the given paths to the data branch and push, rebasing over concurrent pushes."""
    changed = databranch.publish(root, path, message)
    typer.echo("published" if changed else "nothing to publish")
    set_output("published", str(changed).lower())


@app.command("report-failure")
def report_failure(workflow: Annotated[str, typer.Option()], run_url: Annotated[str, typer.Option()]) -> None:
    """Open (or comment on) the failure issue for a workflow."""
    typer.echo(f"issue #{alerts.report_failure(workflow, run_url)}")


@app.command("report-success")
def report_success(workflow: Annotated[str, typer.Option()], run_url: Annotated[str, typer.Option()]) -> None:
    """Close the workflow's failure issue, if one is open."""
    number = alerts.report_success(workflow, run_url)
    typer.echo(f"closed issue #{number}" if number else "no open failure issue")


def era5_key(point: config.Point) -> object:
    return point.pin.model_dump()


@app.command()
def era5(
    root: Root,
    new_only: Annotated[
        bool, typer.Option(help="Backfill new or moved points (capped) instead of the weekly refresh.")
    ] = False,
) -> None:
    """ERA5 daily climate per point: normals + last 90 days for new points, or the last 90 days for the rest."""
    from atlas.sources import era5 as extractor

    http = Http()
    now = datetime.now(UTC)
    state = pointstate.load(root, "era5")
    if new_only:
        cap = config.settings()["open_meteo"]["max_new_points_per_run"]
        todo = pointstate.pending(config.points(), state, era5_key, cap)
        for point in todo:
            shutil.rmtree(point_dir(root, point.id), ignore_errors=True)
            extractor.backfill_normals(http, point, root, now)
            extractor.refresh_recent(http, point, root, now.date(), now, days=SEASON_DAYS)
            pointstate.mark(root, "era5", point, era5_key)
            typer.echo(f"era5 backfilled {point.id}")
        left = len(pointstate.pending(config.points(), pointstate.load(root, "era5"), era5_key))
        if left:
            notice("era5", f"{left} new points left for the next run (cap {cap})")
    else:
        for point in pointstate.current(config.points(), state, era5_key):
            since = now.date() - timedelta(days=SEASON_DAYS)
            days = RECENT_DAYS if extractor.recent_reaches(root, point.id, since) else SEASON_DAYS
            extractor.refresh_recent(http, point, root, now.date(), now, days=days)
            typer.echo(f"era5 refreshed {point.id}")


def glofas_key(point: config.Point) -> object:
    return point.river.model_dump() if point.river else None


@app.command()
def glofas(
    root: Root,
    new_only: Annotated[
        bool, typer.Option(help="Backfill new or moved river points (capped) instead of the weekly refresh.")
    ] = False,
) -> None:
    """GloFAS river discharge per river point: history since 1997 for new points, then the last 60 days + forecast."""
    from atlas.contracts.glofas import point_dir as glofas_dir
    from atlas.sources import glofas as extractor

    http = Http()
    now = datetime.now(UTC)
    rivers = [p for p in config.points() if p.river]
    state = pointstate.load(root, "glofas")
    if new_only:
        cap = config.settings()["open_meteo"]["max_new_points_per_run"]
        for point in pointstate.pending(rivers, state, glofas_key, cap):
            shutil.rmtree(glofas_dir(root, point.id), ignore_errors=True)
            extractor.backfill_history(http, point, root, now.date(), now)
            extractor.refresh_recent(http, point, root, now.date(), now)
            extractor.refresh_forecast(http, point, root, now.date(), now)
            pointstate.mark(root, "glofas", point, glofas_key)
            typer.echo(f"glofas backfilled {point.id}")
        left = len(pointstate.pending(rivers, pointstate.load(root, "glofas"), glofas_key))
        if left:
            notice("glofas", f"{left} new river points left for the next run (cap {cap})")
    else:
        for point in pointstate.current(rivers, state, glofas_key):
            extractor.refresh_recent(http, point, root, now.date(), now)
            extractor.refresh_forecast(http, point, root, now.date(), now)
            typer.echo(f"glofas refreshed {point.id}")


def space_key(point: config.Point) -> object:
    return {"pin": point.pin.model_dump(), "aoi_km": point.aoi_km}


def _evaluate_all(scenes, point, now, rows, failures: list[str]) -> None:
    for scene in scenes:
        try:
            rows.append(space.evaluate(scene, point, now))
        except Exception as error:
            failures.append(scene.scene_id)
            typer.echo(f"::warning title=space::{point.id} {scene.scene_id}: {error}")
            if len(failures) > 10:
                raise


def _space_recent(http: Http, point: config.Point, root: Path, now: datetime, failures: list[str]) -> int:
    s = space.settings()
    path = space.scenes_path(root, point.id)
    rows = space.read_rows(path)
    seen = {r.scene_id for r in rows}
    found = space.search(http, point, now.date() - timedelta(days=s["recent_days"]), now.date(), s["max_scene_cloud"])
    new = [scene for scene in found if scene.scene_id not in seen]
    _evaluate_all(new, point, now, rows, failures)
    if new:
        space.write_rows(rows, path)
    return len(new)


def _space_scenes(root: Path, point: config.Point) -> Path:
    path = space.scenes_path(root, point.id)
    marker = path.parent / "aoi.json"
    fingerprint = pointstate.fingerprint(point, space_key)
    if marker.exists() and json.loads(marker.read_text()) != fingerprint:
        shutil.rmtree(path.parent)
    path.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps(fingerprint))
    return path


def _space_photo(http: Http, point: config.Point, root: Path, now: datetime, failures: list[str]) -> int:
    s = space.settings()
    path = _space_scenes(root, point)
    rows = space.read_rows(path)
    before = len(rows)
    seen = {r.scene_id for r in rows}
    clear = [r.datetime.date() for r in rows if r.aoi_clear_share >= s["photo_clear_share"]]
    start = max([now.date() - timedelta(days=s["photo_lookback_days"]), *clear])
    for scene in space.search(http, point, start, now.date(), s["max_scene_cloud"]):
        if scene.scene_id in seen:
            continue
        tried = len(rows)
        _evaluate_all([scene], point, now, rows, failures)
        if len(rows) > tried and rows[-1].aoi_clear_share >= s["photo_clear_share"]:
            break
    if len(rows) > before:
        space.write_rows(rows, path)
    return len(rows) - before


def _space_backfill(
    http: Http, point: config.Point, root: Path, now: datetime, deadline: float, failures: list[str]
) -> bool:
    s = space.settings()
    path = _space_scenes(root, point)
    rows = space.read_rows(path)
    start = date.fromisoformat(s["backfill_start"])
    found = space.search(http, point, start, now.date(), s["max_scene_cloud"])
    plan = space.backfill_candidates(found, rows, s["backfill_candidates_per_month"])
    try:
        for candidates in plan:
            if time.monotonic() > deadline:
                return False
            for scene in candidates:
                before = len(rows)
                _evaluate_all([scene], point, now, rows, failures)
                if len(rows) > before and rows[-1].usable:
                    break
    finally:
        space.write_rows(rows, path)
    return True


def _space_images(root: Path, out: Path, points: list[config.Point]) -> list[str]:
    state_file = pointstate.state_path(root, "space_images")
    images = json.loads(state_file.read_text()) if state_file.exists() else {}
    written = []
    for point in points:
        rows = space.read_rows(space.scenes_path(root, point.id))
        latest = space.latest_usable(rows) if point.water else space.photo_row(rows)
        if latest is None or images.get(point.id, {}).get("file") == space.image_name(latest):
            continue
        name = space.image_name(latest)
        space.write_webp(space.read_visual(latest.visual_href, point), out / name, space.settings()["image_quality"])
        images[point.id] = {
            "file": name,
            "scene_id": latest.scene_id,
            "datetime": latest.datetime.isoformat(),
            "water_fraction": latest.water_fraction,
            "photo_only": not point.water,
        }
        written.append(name)
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(dict(sorted(images.items())), indent=1) + "\n")
    return written


@app.command("space")
def space_cmd(
    root: Root,
    out: Annotated[
        Path, typer.Option(help="Folder for new WebP images (uploaded to the space-latest release).")
    ] = Path("out/space"),
    new_only: Annotated[bool, typer.Option(help="Backfill new or moved water points since 2019 (capped).")] = False,
) -> None:
    """Sentinel-2 image of every point; water points also get monthly open water since 2019."""
    s = space.settings()
    http = Http()
    now = datetime.now(UTC)
    deadline = time.monotonic() + s["max_minutes_per_run"] * 60
    water = [p for p in config.points() if p.water]
    state = pointstate.load(root, "space")
    failures: list[str] = []
    if new_only:
        for point in pointstate.pending(water, state, space_key, s["max_new_points_per_run"]):
            if not _space_backfill(http, point, root, now, deadline, failures):
                notice("space", f"{point.id}: backfill paused at the time budget; the next run resumes it")
                break
            _space_recent(http, point, root, now, failures)
            pointstate.mark(root, "space", point, space_key)
            typer.echo(f"space backfilled {point.id}")
    else:
        for point in pointstate.current(water, state, space_key):
            typer.echo(f"space {point.id}: {_space_recent(http, point, root, now, failures)} new scenes")
        for point in config.points():
            if not point.water:
                typer.echo(f"space photo {point.id}: {_space_photo(http, point, root, now, failures)} new scenes")
    written = _space_images(root, out, config.points())
    typer.echo(f"images written: {written or 'none'}")
    set_output("images", str(bool(written)).lower())


@app.command("space-prune")
def space_prune(root: Root, release: str = "space-latest") -> None:
    """Delete release images no longer named in state/space_images.json."""
    state_file = pointstate.state_path(root, "space_images")
    if not state_file.exists():
        return
    keep = {v["file"] for v in json.loads(state_file.read_text()).values()}
    assets = json.loads(alerts.run_gh(["release", "view", release, "--json", "assets"]))["assets"]
    for asset in assets:
        if asset["name"].endswith(".webp") and asset["name"] not in keep:
            alerts.run_gh(["release", "delete-asset", release, asset["name"], "--yes"])
            typer.echo(f"deleted {asset['name']}")


@app.command("export-marts")
def export_marts(
    root: Root,
    db: Annotated[Path, typer.Option(help="DuckDB file dbt built.")],
    mart: Annotated[list[str], typer.Option(help="Mart table to export; repeatable.")],
) -> None:
    """Write marts/<name>.json (for the site) and marts/<name>.parquet (for the laptop) to the data branch."""
    import duckdb

    from atlas.contracts.marts import CONTRACTS

    if not db.exists():
        notice("skipped", f"{db} does not exist: dbt built nothing")
        return
    folder = root / "marts"
    folder.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(db), read_only=True) as con:
        tables = {row[0] for row in con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
        for name in mart:
            if not name.replace("_", "").isalnum():
                raise typer.BadParameter(f"not a table name: {name}")
            if name not in tables:
                notice("skipped", f"{name} is not built yet")
                continue
            if contract := CONTRACTS.get(name):
                rel = con.sql(f"SELECT * FROM {name}")
                for row in rel.fetchall():
                    contract.model_validate(dict(zip(rel.columns, row, strict=True)))
            con.execute(f"COPY (SELECT * FROM {name}) TO '{folder / name}.parquet' (FORMAT parquet)")
            con.execute(f"COPY (SELECT * FROM {name}) TO '{folder / name}.json' (FORMAT json, ARRAY true)")
            typer.echo(f"exported {name}")


@app.command("source-watch")
def source_watch(
    root: Root,
    claims: Annotated[Path, typer.Option(help="Folder of published claims/<slug>.json files.")] = Path("claims"),
) -> None:
    """Re-fetch every cited source and check each cited quote is still there [C25]; re-verify issues per entry."""
    from atlas import sourcewatch

    checks = sourcewatch.run(root, claims, Http())
    missing = sum(c.status in sourcewatch.MISSING for c in checks)
    blocked = sorted({c.url for c in checks if c.status == "blocked"})
    typer.echo(f"source watch: {len(checks)} quotes checked, {missing} missing, {len(blocked)} pages blocked")
    for url in blocked:
        typer.echo(f"  blocked: {url}")


@app.command("discovery")
def discovery_cmd(root: Root, country: Annotated[str, typer.Option(help="ISO2 code of a core country.")]) -> None:
    """Wikidata hotspots of one country (≥ 8 sitelinks), with English pageviews and article lengths per language."""
    from atlas import discovery

    path, count = discovery.run_country(Http(), country.upper(), root, datetime.now(UTC))
    typer.echo(f"discovery {country}: {count} hotspots → {path}")


@app.command("seasonality")
def seasonality_cmd(
    root: Root,
    cache: Annotated[Path, typer.Option(help="Tile download cache.")] = Path("cache/jrc"),
) -> None:
    """JRC surface-water seasonality around each new or moved point: stats within 500 m and 2 km, map overlay."""
    from rasterio.errors import RasterioIOError

    now = datetime.now(UTC)
    state = pointstate.load(root, "jrc")
    for point in pointstate.pending(config.points(), state, space_key):
        try:
            rows = seasonality.run_point(point, root, cache, now)
        except RasterioIOError as error:  # during an outage JRC redirects tiles to an HTML page
            (cache / seasonality.tile_name(point.pin.lat, point.pin.lon)).unlink(missing_ok=True)
            typer.echo(f"jrc {point.id}: skipped, {error}")
            continue
        pointstate.mark(root, "jrc", point, space_key)
        typer.echo(f"jrc {point.id}: water within 2 km {rows[-1].water_share:.0%}")


@app.command("water-months")
def water_months_cmd(root: Root) -> None:
    """JRC monthly water history around each new or moved point: one map frame per calendar month, 2016–2021."""
    from atlas import water_months

    now = datetime.now(UTC)
    state = pointstate.load(root, "jrc_months")
    for point in pointstate.pending(config.points(), state, space_key):
        try:
            result = water_months.run_point(point, root, now)
        except RuntimeError as error:
            typer.echo(f"jrc months {point.id}: skipped, {error}")
            continue
        pointstate.mark(root, "jrc_months", point, space_key)
        wettest = max(result["months"], key=lambda m: m["water_share"])
        typer.echo(f"jrc months {point.id}: wettest month {wettest['month']} ({wettest['water_share']:.0%} water)")


def _write_freshness(root: Path, now: datetime) -> list[freshness.SourceFreshness]:
    results = freshness.check(root / "raw", now)
    payload = json.dumps(freshness.as_json(results, now), indent=1) + "\n"
    (root / "freshness.json").write_text(payload)
    (root / "marts").mkdir(exist_ok=True)
    (root / "marts" / "mart_freshness.json").write_text(json.dumps(freshness.as_json(results, now)["sources"]) + "\n")
    (root / "STATUS.md").write_text(freshness.status_markdown(results, now))
    return results


@app.command("freshness")
def freshness_cmd(root: Root) -> None:
    """Write freshness.json, marts/mart_freshness.json and STATUS.md from the data branch's own files."""
    for r in _write_freshness(root, datetime.now(UTC)):
        typer.echo(f"{r.source}: {r.status}")


@app.command()
def heartbeat(
    root: Root,
    main: Annotated[Path, typer.Option(help="Checkout of main (needs full history).")] = Path("."),
) -> None:
    """Weekly: freshness, re-enable workflows GitHub disabled for inactivity, comment on the heartbeat issue."""
    import subprocess

    now = datetime.now(UTC)
    results = _write_freshness(root, now)
    revived = alerts.reenable_inactive()
    failures = alerts.open_failures()
    last_commit = subprocess.run(
        ["git", "-C", str(main), "log", "-1", "--format=%cI"], capture_output=True, text=True, check=True
    ).stdout.strip()
    quiet_days = (now - datetime.fromisoformat(last_commit)).days
    commit_status = quiet_days >= config.settings()["freshness"]["quiet_main_days"]
    if commit_status:
        shutil.copy(root / "STATUS.md", main / "STATUS.md")
    lines = [
        f"**Heartbeat {now:%Y-%m-%d}**",
        "",
        freshness.table(results),
        "",
        f"Workflows re-enabled after GitHub disabled them for inactivity: {', '.join(revived) or 'none'}.",
        f"Open failure issues: {', '.join(f'#{i["number"]}' for i in failures) or 'none'}.",
        f"Last commit on main: {quiet_days} days ago"
        + (" (STATUS.md committed to keep the repo active)." if commit_status else "."),
    ]
    number = alerts.heartbeat_issue()
    alerts.run_gh(["issue", "comment", str(number), "--body", "\n".join(lines)])
    problems = [r.source for r in results if r.status in ("warn", "error")]
    summary = f"stale: {', '.join(problems) or 'none'}; failing: {len(failures)}; re-enabled: {len(revived)}"
    notify.send("Atlas of Why heartbeat", summary, alerts.issue_url(number))
    typer.echo(summary)
    set_output("commit_status", str(commit_status).lower())


HydroDir = Annotated[Path, typer.Option(help="Folder with the hydro-v1 release files.")]


@app.command("static-geo")
def static_geo(
    out: HydroDir,
    cache: Annotated[Path, typer.Option(help="Download cache.")] = Path("cache/static-geo"),
) -> None:
    """Download HydroBASINS L12, HydroRIVERS and Natural Earth seas; clip and slim them to GeoParquet."""
    for name, rows in hydro.build(cache, out).items():
        typer.echo(f"{name}: {rows} rows")


@app.command("halves-check")
def halves_check(
    hydro_dir: HydroDir,
    labels: Annotated[Path, typer.Option()] = config.ROOT / "evals" / "halves_check.yaml",
) -> None:
    """Compare computed halves with the hand labels; fail below the agreement threshold."""
    import yaml

    data = hydro.Hydro(hydro_dir)
    points = yaml.safe_load(labels.read_text())["points"]
    misses = []
    for p in points:
        place = data.locate(p["lat"], p["lon"])
        if place.half != p["half"]:
            misses.append(f"{p['name']}: labelled {p['half']}, computed {place.half} (outlet {place.outlet_sea})")
    agreement = 1 - len(misses) / len(points)
    typer.echo(f"halves_check: {len(points) - len(misses)}/{len(points)} agree ({agreement:.0%})")
    for miss in misses:
        typer.echo(f"  miss: {miss}")
    if agreement < config.settings()["hydro"]["halves_check_min_agreement"]:
        raise typer.Exit(1)


@app.command("pulse-physics")
def pulse_physics_cmd(
    root: Root,
    out: Annotated[Path, typer.Option()] = config.ROOT / "evals" / "results" / "pulse_physics.md",
) -> None:
    """Typical peak discharge month vs the wettest month per river point; writes the eval report."""
    from atlas import pulse_physics
    from atlas.contracts.marts import ClimateRow, PulseRow

    marts = root / "marts"
    if not (marts / "mart_entry_pulse.json").exists() or not (marts / "mart_entry_climate.json").exists():
        notice("pulse-physics", "skipped: mart_entry_pulse or mart_entry_climate not exported yet")
        return
    pulse = [PulseRow.model_validate(r) for r in json.loads((marts / "mart_entry_pulse.json").read_text())]
    climate = [ClimateRow.model_validate(r) for r in json.loads((marts / "mart_entry_climate.json").read_text())]
    found = pulse_physics.lags(pulse, climate)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(pulse_physics.report(found))
    for lag in found:
        typer.echo(f"pulse_physics {lag.point_id}: lag {lag.lag_months} months ({'ok' if lag.ok else 'inspect'})")


@app.command("hydro")
def hydro_cmd(root: Root, hydro_dir: HydroDir) -> None:
    """Basin, outlet sea, half and Season systems for every point, written to raw/hydro/points.parquet."""
    import duckdb

    data = hydro.Hydro(hydro_dir)
    seasons = [config.season(sid) for sid in config.season_ids()]
    anchors = {s.id: hydro.resolve_anchors(s, data) for s in seasons}
    rows = []
    for p in config.points():
        place = data.locate(p.pin.lat, p.pin.lon)
        systems = [
            f"{s.id}/{system}"
            for s in seasons
            for system in hydro.systems_for(place, p.pin.lat, p.pin.lon, p.country, s, anchors[s.id])
        ]
        reach = data.largest_reach(*river_cell(root, p)) if p.river else None
        reach_values = (reach.reach_id, reach.discharge_cms, reach.km) if reach else (None, None, None)
        rows.append((p.id, *vars(place).values(), systems, *reach_values))
    path = root / "raw" / "hydro" / "points.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = ", ".join(["point_id VARCHAR", *HYDRO_COLUMNS, "systems VARCHAR[]", *REACH_COLUMNS])
    with duckdb.connect() as con:
        con.execute(f"CREATE TABLE points ({columns})")
        con.executemany(
            f"INSERT INTO points VALUES ({', '.join('?' * (len(HYDRO_COLUMNS) + len(REACH_COLUMNS) + 2))})", rows
        )
        con.execute(f"COPY (SELECT * FROM points ORDER BY point_id) TO '{path}' (FORMAT parquet)")
    typer.echo(f"hydro: {len(rows)} points")


def river_cell(root: Path, point: config.Point) -> tuple[float, float]:
    import duckdb

    from atlas.contracts.glofas import point_dir as glofas_dir

    history = glofas_dir(root, point.id) / "history.parquet"
    if history.exists():
        with duckdb.connect() as con:
            row = con.execute(f"SELECT api_latitude, api_longitude FROM read_parquet('{history}') LIMIT 1").fetchone()
        if row:
            return float(row[0]), float(row[1])
    return point.river.lat, point.river.lon


HYDRO_COLUMNS = [
    "basin_id BIGINT",
    "main_basin_id BIGINT",
    "endo INTEGER",
    "coast INTEGER",
    "outlet_sea VARCHAR",
    "nearest_sea VARCHAR",
    "km_to_sea DOUBLE",
    "half VARCHAR",
    "override VARCHAR",
]
REACH_COLUMNS = ["river_reach_id BIGINT", "river_reach_cms DOUBLE", "river_reach_km DOUBLE"]


if __name__ == "__main__":
    app(prog_name="atlas-data")


OUT_OF_AREA_KM = 20  # Wikidata places items with headquarters or reference coordinates far outside the country


@app.command("hotspots-place")
def hotspots_place(root: Root, hydro_dir: HydroDir) -> None:
    """Kind, basin, outlet sea, half and Season systems for every hotspot → raw/wikidata/place.parquet."""
    import duckdb

    data = hydro.Hydro(hydro_dir)
    kinds = config.place_kinds()
    seasons = [config.season(sid) for sid in config.season_ids()]
    anchors = {s.id: hydro.resolve_anchors(s, data) for s in seasons}
    files = sorted((root / "raw" / "wikidata").glob("country=*/hotspots.parquet"))
    if not files:
        notice("hotspots-place", "no hotspot files")
        return
    with duckdb.connect() as con:
        spots = con.execute(
            f"SELECT qid, country, lat, lon, p31 FROM read_parquet({[str(f) for f in files]}, union_by_name = true) "
            "QUALIFY row_number() OVER (PARTITION BY qid ORDER BY fetched_at DESC, country) = 1 ORDER BY qid"
        ).fetchall()
        rows = []
        for qid, country, lat, lon, p31 in spots:
            kind = kinds.kind_of(p31 or [])
            if kind in kinds.excluded:
                rows.append((qid, kind, None, None, None, None, None, []))
                continue
            place = data.locate(lat, lon)
            if place.basin_id is None and (place.km_to_sea or 0) > OUT_OF_AREA_KM:
                rows.append((qid, "out_of_area", None, None, None, None, None, []))
                continue
            systems = [
                f"{s.id}/{system}"
                for s in seasons
                for system in hydro.systems_for(place, lat, lon, country, s, anchors[s.id])
            ]
            rows.append(
                (qid, kind, place.basin_id, place.main_basin_id, place.outlet_sea, place.half, place.endo, systems)
            )
        con.execute(
            "CREATE TABLE place (qid VARCHAR, kind VARCHAR, basin_id BIGINT, main_basin_id BIGINT, outlet_sea VARCHAR, "
            "half VARCHAR, endo INTEGER, systems VARCHAR[])"
        )
        con.executemany("INSERT INTO place VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
        path = root / "raw" / "wikidata" / "place.parquet"
        con.execute(f"COPY (SELECT * FROM place ORDER BY qid) TO '{path}' (FORMAT parquet)")
    typer.echo(f"hotspots-place: {len(rows)} hotspots")
