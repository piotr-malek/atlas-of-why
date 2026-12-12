import typer
from pydantic import BaseModel

from atlas import __version__, config, db, embed, llm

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


@app.command()
def init() -> None:
    """Create or upgrade the local database and load reference data. Safe to run again."""
    ran = db.init()
    typer.echo(f"{db.db_path()}: " + (f"applied {', '.join(ran)}" if ran else "schema up to date"))


@app.command()
def status() -> None:
    """Show the database state, recent runs and stale outputs."""
    path = db.db_path()
    if not path.exists():
        typer.echo(f"{path} does not exist yet; run `atlas init`.")
        raise typer.Exit(1)
    with db.connect() as con:
        versions = sorted(db.applied(con))
        typer.echo(f"database {path}, migrations {versions}")
        counts = {t: n for t, n in db.table_counts(con).items() if n and t != "schema_migrations"}
        typer.echo("rows: " + (", ".join(f"{t} {n}" for t, n in counts.items()) or "none"))
        rows = con.execute(
            """
            SELECT step, count(*) FILTER (WHERE status = 'ok'), count(*) FILTER (WHERE status = 'error'),
                   round(avg(duration_s), 1), max(started_at)
            FROM runs
            GROUP BY 1
            ORDER BY 1
            """
        ).fetchall()
        for step, ok, errors, avg_s, last in rows:
            typer.echo(f"  {step}: {ok} ok, {errors} errors, avg {avg_s} s, last {last:%Y-%m-%d %H:%M}")
        stale = llm.stale_counts(con)
        typer.echo("stale: " + (", ".join(f"{k} {v}" for k, v in stale.items()) or "none"))


class SmokeAnswer(BaseModel):
    river: str
    country: str


@app.command()
def smoke(refresh: bool = typer.Option(False, help="Ignore a cached result and call the model again.")) -> None:
    """Check the local models: one schema-checked chat answer and one embedding, both logged in `runs`."""
    db.init()
    with db.connect() as con:
        answer, result = llm.chat_json(
            con,
            llm.prompt("smoke"),
            {"lake": "Vembanad Lake"},
            SmokeAnswer,
            step="smoke",
            entity="vembanad",
            refresh=refresh,
        )
        source = "cached run" if result.cached else f"{result.prompt_tokens} + {result.output_tokens} tokens"
        typer.echo(f"chat: {answer.river} ({answer.country}), run {result.run_id}, {source}")
        vectors = embed.embed(con, ["Kuttanad lies below sea level."], step="smoke_embed", entity="kuttanad")
        typer.echo(f"embed: {len(vectors)} vector of {len(vectors[0])} dims")
