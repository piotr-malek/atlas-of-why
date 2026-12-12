import typer

from atlas import __version__

app = typer.Typer(help="Atlas of Why: data jobs run by GitHub Actions.", no_args_is_help=True)


@app.command()
def version() -> None:
    """Print the package version."""
    typer.echo(__version__)


@app.command()
def noop() -> None:
    """Placeholder until the first data job lands (step 6)."""
