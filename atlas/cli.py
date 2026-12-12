import typer

from atlas import __version__, config

app = typer.Typer(help="Atlas of Why: laptop pipeline.", no_args_is_help=True)


@app.command()
def version() -> None:
    """Print the package version."""
    typer.echo(__version__)


@app.command("check-config")
def check_config() -> None:
    """Validate every file in config/ and their cross-references."""
    problems = config.check()
    for problem in problems:
        typer.echo(problem, err=True)
    if problems:
        raise typer.Exit(1)
    counts = f"{len(config.forces())} forces, {len(config.scope().countries)} countries"
    typer.echo(f"config ok: {counts}, seasons {config.season_ids()}")
