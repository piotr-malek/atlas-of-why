import json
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
    until: Annotated[
        str, typer.Option(help="Last step to run: expand, gather, chunk, extract, consolidate or dossier.")
    ] = "dossier",
    refresh: Annotated[bool, typer.Option(help="Redo the steps even when their output exists.")] = False,
) -> None:
    """Dig a kept question: expand, gather, chunk, extract claims, consolidate them, write the dossier."""
    from atlas import chunk, dig, gather
    from atlas.http import Http

    steps = ["expand", "gather", "chunk", "extract", "consolidate", "dossier"]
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
        has_sources = con.execute("SELECT count(*) FROM sources WHERE question_id = ?", [question.id]).fetchone()[0]
        if refresh or not has_sources:
            http = Http(cache_dir=db.data_dir() / "cache" / "http")
            count = gather.gather(con, question, http, refresh=refresh)
            families = con.execute(
                "SELECT family, count(*) FROM sources WHERE question_id = ? GROUP BY 1 ORDER BY 2 DESC", [question.id]
            ).fetchall()
            typer.echo(f"gather: {count} sources ({', '.join(f'{f} {n}' for f, n in families)})")
        if until == "gather":
            return
        has_chunks = con.execute(
            "SELECT count(*) FROM chunks WHERE source_id IN (SELECT id FROM sources WHERE question_id = ?)",
            [question.id],
        ).fetchone()[0]
        if refresh or not has_chunks:
            total, kept = chunk.chunk_and_embed(con, question)
            typer.echo(f"chunk: kept {kept} of {total} chunks")
        if until == "chunk":
            return
        run_dig_tail(con, question, steps[steps.index("extract") : steps.index(until) + 1], refresh)


def run_dig_tail(con, question, steps: list[str], refresh: bool) -> None:
    import time

    from atlas import extract

    if "extract" in steps:
        started = time.monotonic()

        def progress(n: int, total: int, kept: int, rejected: int) -> None:
            if n % 10 == 0 or n == total:
                typer.echo(
                    f"  extract {n}/{total} chunks: {kept} claims, {rejected} rejected, "
                    f"{time.monotonic() - started:.0f} s"
                )

        kept, rejected = extract.extract(con, question, refresh=refresh, progress=progress)
        typer.echo(f"extract: {kept} claims kept, {rejected} rejected")
    if "consolidate" in steps:
        from atlas import consolidate

        counts = consolidate.consolidate(con, question, refresh=refresh)
        typer.echo("consolidate: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    if "dossier" in steps:
        from atlas import dossier

        path = dossier.write_dossier(con, question, refresh=refresh)
        typer.echo(f"dossier: {path}")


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


def _known_refs(con, question_id: str, point_id: str | None) -> set[str]:
    from atlas.draft import fact_marker

    groups = con.execute("SELECT id FROM claim_groups WHERE question_id = ?", [question_id]).fetchall()
    facts = con.execute("SELECT id FROM data_facts WHERE point_id = ?", [point_id]).fetchall() if point_id else []
    return {g[0].removeprefix(f"{question_id}:") for g in groups} | {fact_marker(f[0]) for f in facts}


def _place_names(con, question_id: str, point_id: str | None) -> list[str]:
    from atlas import dig

    try:
        names = [dig.load(con, question_id).place]
    except KeyError:
        names = []
    point = next((p for p in config.points() if p.id == point_id), None)
    if point:
        names += [point.name, point.name.split(",")[0], point.name.split(" and ")[0]]
    return [n for n in dict.fromkeys(names) if n]


@app.command("draft")
def draft_cmd(
    question_id: Annotated[str, typer.Argument(help="A question with a dossier.")],
    angle: Annotated[int, typer.Option(help="Which of the dossier's angles to take (0-based).")] = 0,
    slug: Annotated[str | None, typer.Option(help="Entry slug; defaults to the point id.")] = None,
    refresh: Annotated[bool, typer.Option(help="Call the model again even if this draft was made before.")] = False,
) -> None:
    """Draft an entry from a dossier into the workbench; an edited draft is never overwritten."""
    from atlas import dig, draft

    with db.connect() as con:
        path = draft.write_draft(con, dig.load(con, question_id), angle=angle, slug=slug, refresh=refresh)
    typer.echo(f"draft: {path}")


@app.command("research")
def research_cmd(
    question_id: Annotated[str, typer.Argument(help="A question id from the questions table.")],
    refresh: Annotated[bool, typer.Option(help="Research again even if done before.")] = False,
) -> None:
    """Research a question with Claude Code on the web; code checks every quote; replaces the question's claims."""
    from atlas import dig, research

    with db.connect() as con:
        result = research.research(con, dig.load(con, question_id), refresh=refresh)
    typer.echo(
        f"research: {result['claims']} claims kept from {result['sources']} sources, {result['rejected']} rejected"
    )


@app.command("review")
def review_cmd(
    slug: Annotated[str, typer.Argument(help="Entry slug.")],
    refresh: Annotated[bool, typer.Option(help="Review again even if this text was reviewed.")] = False,
) -> None:
    """A first reader's report: checklist K1-K9 and the questions the story leaves open."""
    from atlas import review

    with db.connect() as con:
        path, _ = review.review(con, slug, refresh=refresh)
    typer.echo(f"review: {path}")


@app.command("notes")
def notes_cmd(
    slug: Annotated[str, typer.Argument(help="Entry slug.")],
    refresh: Annotated[bool, typer.Option(help="Ask again even if done for this text.")] = False,
) -> None:
    """Write science notes for the general mechanisms a story relies on, verify them and link them in the story."""
    from atlas import entries, notes, verify

    with db.connect() as con:
        for note in notes.write_notes(con, slug, refresh=refresh):
            if note.get("new"):
                verify.verify(con, f"note-{note['slug']}")
                entries.refresh(con, f"note-{note['slug']}")
            typer.echo(f"note: {note}")


@app.command("story")
def story_cmd(
    question_id: Annotated[str, typer.Argument(help="A question id from the questions table.")],
    slug: Annotated[str | None, typer.Option(help="Entry slug; defaults to the point id.")] = None,
    take_over_draft: Annotated[
        bool, typer.Option(help="Replace another question's entry under this slug if it is still a draft.")
    ] = False,
    refresh: Annotated[bool, typer.Option(help="Redo research and drafting even if done before.")] = False,
) -> None:
    """Plan, research, write, review, verify and repair one story; rerun after a usage limit to skip finished steps."""
    from atlas import dig, draft, entries, lint, llm, notes, repair, research, review, verify
    from atlas import plan as plans

    try:
        with db.connect() as con:
            question = dig.load(con, question_id)
            story_plan = plans.make_plan(con, question, refresh=refresh)
            typer.echo(f"plan: {len(plans.question_ids(story_plan))} questions")
            done = (db.data_dir() / "workbench" / "research" / f"{question.id}.json").exists()
            if refresh or not done:
                result = research.research(con, question, refresh=refresh)
                typer.echo(f"research: {result['claims']} claims from {result['sources']} sources")
            path = draft.write_story(
                con, question, story_plan, slug=slug, refresh=refresh, take_over_draft=take_over_draft
            )
            typer.echo(f"draft: {path}")
            entry = entries.get(con, path.stem.removesuffix(".regenerated"))
            for note in notes.write_notes(con, entry.slug):
                typer.echo(f"note: {note}")
                if note.get("new"):
                    verify.verify(con, f"note-{note['slug']}")
                    entries.refresh(con, f"note-{note['slug']}")
            entry = entries.get(con, entry.slug)
            problems = lint.lint(
                entry.path.read_text(),
                _place_names(con, entry.question_id, entry.point_id),
                _known_refs(con, entry.question_id, entry.point_id),
            )
            errors = sum(p.level == "error" for p in problems)
            typer.echo(f"lint: {errors} errors, {len(problems) - errors} warnings")
            report, result = review.review(con, entry.slug)
            passed = sum(getattr(result.checklist, k).passed for k in review.CHECKLIST)
            typer.echo(f"review: checklist {passed}/{len(review.CHECKLIST)}, {report}")
            report = verify.verify(con, entry.slug)
            results = json.loads(report.with_suffix(".json").read_text())
            if fixed := repair.repair(con, entry.slug, results):
                report = verify.verify(con, entry.slug, reuse=results)
            typer.echo(f"verify: {report} ({fixed} sentences repaired)")
            typer.echo(f"status: {entries.refresh(con, entry.slug)}")
    except llm.ClaudeLimit as e:
        typer.echo(f"Claude usage window is full ({e}). Run the same command later: finished steps are cached.")
        raise typer.Exit(2) from e


@app.command("gold-import")
def gold_import_cmd(slug: Annotated[str, typer.Argument(help="Gold set slug (evals/gold/<slug>).")]) -> None:
    """Load a gold claim set and register its workbench story as an entry, ready for lint, verify and publish."""
    from atlas import gold

    with db.connect() as con:
        result = gold.import_entry(con, slug)
    replaced = f"; replaced the {result['replaced'][0]} entry" if result["replaced"] else ""
    typer.echo(f"{slug}: {result['claims']} claims, {result['sources']} sources, as {result['question_id']}{replaced}")


@app.command("lint")
def lint_cmd(slug: Annotated[str, typer.Argument(help="Entry slug.")]) -> None:
    """Deterministic checks before verify [C33]: template, word counts, banned phrases, title, claim ids, NEEDs."""
    from atlas import entries, lint

    with db.connect() as con:
        entry = entries.get(con, slug)
        problems = lint.lint(
            entry.path.read_text(),
            _place_names(con, entry.question_id, entry.point_id),
            _known_refs(con, entry.question_id, entry.point_id),
        )
    for p in problems:
        typer.echo(f"{p.level:5} {p.where}: {p.message}")
    errors = sum(p.level == "error" for p in problems)
    typer.echo(f"lint: {errors} errors, {len(problems) - errors} warnings")
    if errors:
        raise typer.Exit(1)


@app.command("verify")
def verify_cmd(
    slug: Annotated[str, typer.Argument(help="Entry slug.")],
    refresh: Annotated[bool, typer.Option(help="Re-check sentences already checked.")] = False,
) -> None:
    """Check every sentence against the claims it cites; writes a report to the workbench."""
    from atlas import entries, verify

    with db.connect() as con:
        path = verify.verify(con, slug, refresh=refresh)
        status = entries.refresh(con, slug)
    typer.echo(f"verify report: {path}\nstatus: {status}")


@app.command("eval")
def eval_cmd(
    name: Annotated[str, typer.Argument(help="recall, precision, sensitivity or runtime.")],
    slug: Annotated[str, typer.Option(help="Gold slug, e.g. kuttanad.")] = "kuttanad",
    question_id: Annotated[str, typer.Option(help="Dug question id; default gold-<slug>.")] = "",
) -> None:
    """Run one eval and write its result to evals/results/."""
    from atlas import evals

    question_id = question_id or f"gold-{slug}"
    with db.connect() as con:
        if name == "recall":
            result = evals.claim_recall(con, slug, question_id)
            summary = (
                f"recall {result['recall_cited']:.0%} cited, {result['recall_dossier']:.0%} in the dossier, "
                f"{result['recall_extracted']:.0%} extracted"
            )
        elif name == "precision":
            result = evals.extraction_precision(con, question_id)
            summary = f"precision {result['supported']}/{result['sample']}"
        elif name == "sensitivity":
            result = evals.verify_sensitivity(con, slug)
            summary = (
                f"flagged {result['flagged']}/{result['plants']}, originals supported {result['originals_supported']}"
            )
        elif name == "runtime":
            result = evals.runtime(con, question_id)
            summary = f"runtime {result['minutes']} min"
        else:
            raise typer.BadParameter("name must be recall, precision, sensitivity or runtime")
    typer.echo(f"{summary}\nresult: {evals.write_result(result)}")


@app.command("approve")
def approve_cmd(
    slug: Annotated[str, typer.Argument(help="Entry slug.")],
    read_sensitivity: Annotated[bool, typer.Option(help="You read the high-sensitivity note.")] = False,
) -> None:
    """Approve the entry's current text (its hash); any later change drops it back to edited [C34]."""
    from atlas import entries

    with db.connect() as con:
        try:
            entries.approve(con, slug, read_sensitivity=read_sensitivity, now=datetime.now(UTC).replace(tzinfo=None))
        except entries.StatusError as error:
            typer.echo(str(error), err=True)
            raise typer.Exit(1) from error
    typer.echo(f"{slug} approved")


@app.command("publish")
def publish_cmd(
    slug: Annotated[str, typer.Argument(help="An approved entry.")],
    out: Annotated[str | None, typer.Option(help="Write into this folder instead of the repo (a dry run).")] = None,
    wayback: Annotated[
        bool, typer.Option(help="Ask the Wayback Machine to save each cited non-Wikipedia source.")
    ] = True,
    push: Annotated[bool, typer.Option(help="Commit and push the entry and its claims file.")] = True,
) -> None:
    """Publish an approved entry: footnotes, claims/<slug>.json, Wayback saves, commit and push."""
    from pathlib import Path

    from atlas import entries

    with db.connect() as con:
        try:
            paths = entries.publish(
                con, slug, out=Path(out) if out else None, wayback=wayback and out is None, push=push and out is None
            )
        except entries.StatusError as error:
            typer.echo(str(error), err=True)
            raise typer.Exit(1) from error
    typer.echo("wrote " + ", ".join(map(str, paths)))


@app.command("entries")
def entries_cmd() -> None:
    """List entries with their status, refreshed from their files."""
    from atlas import entries

    with db.connect() as con:
        for (slug,) in con.execute("SELECT slug FROM entries ORDER BY slug").fetchall():
            typer.echo(f"{slug}: {entries.refresh(con, slug)}")


@app.command("season")
def season_cmd(
    season_id: Annotated[str, typer.Argument(help="A season id from config/seasons, e.g. s01.")],
    overpass: Annotated[bool, typer.Option(help="Count OSM feature types near each place (slow).")] = True,
) -> None:
    """Shortlist the season's hotspots and enrich them (Wikipedia leads, image licence, OSM, OpenAlex)."""
    from atlas import season
    from atlas.http import Http

    http = Http(cache_dir=db.data_dir() / "cache" / "http")
    with db.connect() as con:
        shortlisted = season.build(
            con, season_id, http, overpass=overpass, progress=lambda n, total: typer.echo(f"  {n}/{total}", err=True)
        )
    typer.echo(f"{season_id}: {shortlisted} hotspots shortlisted")


@app.command("questions")
def questions_cmd(
    season_id: Annotated[str, typer.Argument(help="A season id, e.g. s01.")],
    limit: Annotated[int | None, typer.Option(help="Only the top N shortlisted hotspots.")] = None,
) -> None:
    """Write 1-5 question cards per shortlisted hotspot, drop near-duplicates, score them."""
    from atlas import questions

    def progress(n: int, total: int, made: int, dropped: int) -> None:
        typer.echo(f"  {n}/{total} hotspots, {made} cards, {dropped} duplicates dropped", err=True)

    with db.connect() as con:
        made, dropped = questions.generate(con, season_id, limit=limit, progress=progress)
    typer.echo(f"{season_id}: {made} cards written, {dropped} near-duplicates dropped")


@app.command("triage")
def triage_cmd(
    season_id: Annotated[str, typer.Argument(help="A season id, e.g. s01.")] = "s01",
    port: Annotated[int, typer.Option(help="Port on localhost.")] = 8765,
) -> None:
    """Open the triage page on localhost: keep, skip or set aside question cards."""
    import uvicorn

    from atlas import triage

    typer.echo(f"http://127.0.0.1:{port}/")
    uvicorn.run(triage.create_app(season_id), host="127.0.0.1", port=port, log_level="warning")
