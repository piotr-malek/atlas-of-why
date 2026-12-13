from datetime import UTC, datetime
from typing import Annotated

import typer
from pydantic import BaseModel

from atlas import __version__, advice, config, db, embed, llm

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
        fetched = {iso2: advice.latest(con, iso2) for iso2 in sorted(config.scope().iso2s)}
        never = [iso2 for iso2, a in fetched.items() if a is None]
        now = datetime.now(UTC).replace(tzinfo=None)
        old = [iso2 for iso2, a in fetched.items() if a and (now - a.fetched_at).days > advice.STALE_DAYS]
        if never or old:
            typer.echo(
                f"travel advice: older than {advice.STALE_DAYS} days {old or 'none'}, never fetched {never or 'none'}"
            )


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


@app.command("advice")
def advice_cmd(
    country: Annotated[str | None, typer.Argument(help="ISO2 code, e.g. IN. Omit with --all or --status.")] = None,
    all_countries: Annotated[bool, typer.Option("--all", help="Fetch advice for every core country.")] = False,
    show_status: Annotated[bool, typer.Option("--status", help="List stored advice and its age.")] = False,
    entry: Annotated[str | None, typer.Option(help="Entry slug to record a decision for.")] = None,
    decision: Annotated[str | None, typer.Option(help="ok or avoid (with --entry).")] = None,
    quote: Annotated[str, typer.Option(help="The advice text the decision rests on.")] = "",
) -> None:
    """Fetch GOV.UK travel advice, show its effect, or record an entry's ok/avoid decision."""
    from atlas.http import Http

    now = datetime.now(UTC).replace(tzinfo=None)
    countries = {c.iso2: c for c in config.scope().countries}
    with db.connect() as con:
        if show_status:
            for iso2 in countries:
                stored = advice.latest(con, iso2)
                if stored is None:
                    typer.echo(f"{iso2}: never fetched")
                    continue
                age = (now - stored.fetched_at).days
                flag = "  STALE: refetch" if age > advice.STALE_DAYS else ""
                typer.echo(f"{iso2}: {stored.level:<13} fetched {age} days ago{flag}")
            return
        if entry:
            if decision not in ("ok", "avoid") or not country:
                raise typer.BadParameter("--entry needs COUNTRY and --decision ok|avoid")
            used = advice.decide(con, entry, country.upper(), decision, quote)
            typer.echo(f"{entry}: {decision} (advice fetched {used.fetched_at:%Y-%m-%d})")
            return
        targets = list(countries) if all_countries else [country.upper()] if country else []
        if not targets:
            raise typer.BadParameter("give a COUNTRY, --all or --status")
        http = Http()
        for iso2 in targets:
            fetched = advice.fetch(http, countries[iso2], now)
            advice.store(con, fetched)
            typer.echo(f"{iso2}: {fetched.level} {fetched.alert_status} {fetched.url}")
            if fetched.level == "parts":
                typer.echo("  " + fetched.summary.replace("\n", "\n  "))


@app.command("dig")
def dig_cmd(
    question_id: Annotated[str, typer.Argument(help="A question id from the questions table.")],
    until: Annotated[str, typer.Option(help="Last step to run: expand, gather or chunk.")] = "chunk",
    refresh: Annotated[bool, typer.Option(help="Redo the steps even when their output exists.")] = False,
) -> None:
    """Expand a kept question into sub-questions, gather up to 25 sources, and keep the relevant chunks."""
    from atlas import chunk, dig, gather
    from atlas.http import Http

    steps = ["expand", "gather", "chunk"]
    if until not in steps:
        raise typer.BadParameter(f"--until must be one of {', '.join(steps)}")
    with db.connect() as con:
        question = dig.load(con, question_id)
        has_subs = con.execute("SELECT count(*) FROM subquestions WHERE question_id = ?", [question.id]).fetchone()[0]
        if refresh or not has_subs:
            expansion = dig.expand(con, question, refresh=refresh)
            typer.echo(f"expand: {len(expansion.sub_questions)} sub-questions, {len(question.assumptions)} assumptions")
        if until == "expand":
            return
        http = Http(cache_dir=db.data_dir() / "cache" / "http")
        count = gather.gather(con, question, http, refresh=refresh)
        families = con.execute(
            "SELECT family, count(*) FROM sources WHERE question_id = ? GROUP BY 1 ORDER BY 2 DESC", [question.id]
        ).fetchall()
        typer.echo(f"gather: {count} sources ({', '.join(f'{f} {n}' for f, n in families)})")
        if until == "gather":
            return
        total, kept = chunk.chunk_and_embed(con, question)
        typer.echo(f"chunk: kept {kept} of {total} chunks")


@app.command("sync")
def sync_cmd(
    push: Annotated[bool, typer.Option(help="Commit and push config/points.yaml to main when it changed.")] = True,
) -> None:
    """Push new points, pull the data branch into data/databranch and load its marts, data facts and points."""
    from atlas import sync

    with db.connect() as con:
        result = sync.sync(con, db.data_dir() / "databranch", config.ROOT, push=push)
    if result.points_pushed:
        typer.echo(f"pushed config/points.yaml ({result.points_pushed}); entry-assets will backfill the new points")
    typer.echo(f"data branch {result.commit}")
    typer.echo("marts: " + (", ".join(f"{name} {n}" for name, n in result.marts.items()) or "none"))
    typer.echo(f"data facts {result.facts}, points {result.points}")
    if result.not_fresh:
        typer.echo("not fresh: " + ", ".join(result.not_fresh))
