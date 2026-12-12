import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer

from atlas import __version__, alerts, config, databranch, pointstate
from atlas.contracts.era5 import point_dir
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
    try:
        if new_only:
            cap = config.settings()["open_meteo"]["max_new_points_per_run"]
            todo = pointstate.pending(config.points(), state, era5_key, cap)
            for point in todo:
                shutil.rmtree(point_dir(root, point.id), ignore_errors=True)
                extractor.backfill_normals(http, point, root, now)
                extractor.refresh_recent(http, point, root, now.date(), now)
                pointstate.mark(root, "era5", point, era5_key)
                typer.echo(f"era5 backfilled {point.id}")
            left = len(pointstate.pending(config.points(), pointstate.load(root, "era5"), era5_key))
            if left:
                notice("era5", f"{left} new points left for the next run (cap {cap})")
        else:
            for point in pointstate.current(config.points(), state, era5_key):
                extractor.refresh_recent(http, point, root, now.date(), now)
                typer.echo(f"era5 refreshed {point.id}")
    except NotImplementedError as error:
        notice("era5", f"skipped: {error}")
