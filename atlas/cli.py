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


def _set_reader(name: str | None) -> str | None:
    import os

    from atlas import read

    if name:
        if name not in read.READERS:
            raise typer.BadParameter(f"use one of {', '.join(read.READERS)}")
        os.environ["ATLAS_READER"] = name
    return name


Reader = Annotated[
    str | None,
    typer.Option(
        callback=_set_reader,
        help="Who reads the pages: gemma (local, free, the default) or haiku (Claude subscription, faster).",
    ),
]


@app.command("review")
def review_cmd(
    slug: Annotated[str, typer.Argument(help="Entry slug.")],
    refresh: Annotated[bool, typer.Option(help="Review again even if this text was reviewed.")] = False,
) -> None:
    """A first reader's report: checklist K1-K9 and the questions the story leaves open."""
    from atlas import review

    db.init()
    with db.connect() as con:
        path, _ = review.review(con, slug, refresh=refresh)
    typer.echo(f"review: {path}")


@app.command("notes")
def notes_cmd(
    slug: Annotated[str, typer.Argument(help="Entry slug.")],
    refresh: Annotated[bool, typer.Option(help="Ask again even if done for this text.")] = False,
    reader: Reader = None,
) -> None:
    """Write science notes for the mechanisms a story relies on, verify and repair them, link them in the story."""
    from atlas import entries, gaps, notes

    db.init()
    with db.connect() as con:
        for note in notes.write_notes(con, slug, refresh=refresh):
            if note.get("new"):
                gaps.close(con, f"note-{note['slug']}", http=None)
                entries.refresh(con, f"note-{note['slug']}")
            typer.echo(f"note: {note}")


def _close(con, slug: str, urls: list[str] | None = None, reuse: list[dict] | None = None) -> None:
    import time

    from atlas import gaps
    from atlas.http import Http

    started = time.monotonic()

    def progress(n: int, total: int, kept: int) -> None:
        typer.echo(f"  gaps: read {n}/{total} pages: {kept} claims, {time.monotonic() - started:.0f} s")

    http = Http(cache_dir=db.data_dir() / "cache" / "http")
    checked, fixed, path, left = gaps.close(con, slug, http=http, urls=urls or [], reuse=reuse, progress=progress)
    typer.echo(f"verify: {checked} ({fixed} sentences repaired)")
    typer.echo(f"gaps: {path} ({len(left)} still open)")


def _visit(con, question, slug: str, *, refresh: bool = False) -> None:
    import time

    from atlas import entries, visit
    from atlas.http import Http

    started = time.monotonic()

    def progress(n: int, total: int, kept: int) -> None:
        typer.echo(f"  visit: read {n}/{total} pages: {kept} claims, {time.monotonic() - started:.0f} s")

    title = lint_front(entries.get(con, slug).path).get("title", "")
    found = visit.research_visit(
        con,
        question,
        title=title,
        http=Http(cache_dir=db.data_dir() / "cache" / "http"),
        refresh=refresh,
        progress=progress,
    )
    typer.echo(f"visit sources: {found['claims']} claims from {found['pages']} pages")
    typer.echo(f"visit: {visit.write_visit(con, slug, refresh=refresh)}")
    typer.echo(f"this week lines: {visit.write_now(con, slug, refresh=refresh)}")
    from atlas import places

    typer.echo(
        f"places: {places.find(con, slug, http=Http(cache_dir=db.data_dir() / 'cache' / 'http'), refresh=refresh)}"
    )


def lint_front(path) -> dict:
    from atlas import lint

    return lint.split_entry(path.read_text())[0]


@app.command("visit")
def visit_cmd(
    slug: Annotated[str, typer.Argument(help="Entry slug.")],
    refresh: Annotated[bool, typer.Option(help="Find, read and write again even if done before.")] = False,
    reader: Reader = None,
) -> None:
    """Research and write the visitor block (place line, what you'll see, getting there, best time), then verify."""
    from atlas import dig, entries, llm, verify

    db.init()
    try:
        with db.connect() as con:
            entry = entries.get(con, slug)
            _visit(con, dig.load(con, entry.question_id), slug, refresh=refresh)
            _close(con, slug, reuse=verify.latest_results(con, slug))
            typer.echo(f"status: {entries.refresh(con, slug)}")
            _inbox(con)
    except llm.ClaudeLimit as e:
        typer.echo(f"Claude usage window is full ({e}). Run the same command later: finished steps are cached.")
        raise typer.Exit(2) from e


@app.command("now")
def now_cmd(
    slug: Annotated[str, typer.Argument(help="Entry slug.")],
    refresh: Annotated[bool, typer.Option(help="Write the lines again even if done before.")] = False,
) -> None:
    """Write the this-week lines (what low, usual and high water mean here) into the visitor block, then verify."""
    from atlas import entries, llm, verify, visit

    db.init()
    try:
        with db.connect() as con:
            typer.echo(f"this week lines: {visit.write_now(con, slug, refresh=refresh)}")
            typer.echo(f"verify report: {verify.verify(con, slug)}")
            typer.echo(f"status: {entries.refresh(con, slug)}")
            _inbox(con)
    except llm.ClaudeLimit as e:
        typer.echo(f"Claude usage window is full ({e}). Run the same command later: finished steps are cached.")
        raise typer.Exit(2) from e


@app.command("places")
def places_cmd(
    slug: Annotated[str, typer.Argument(help="Entry slug.")],
    refresh: Annotated[bool, typer.Option(help="List the names again even if done before.")] = False,
) -> None:
    """List the named places in a story and place each one on the map (gemma + Wikidata/OpenStreetMap, free)."""
    from atlas import places
    from atlas.http import Http

    db.init()
    with db.connect() as con:
        out = places.find(con, slug, http=Http(cache_dir=db.data_dir() / "cache" / "http"), refresh=refresh)
    for p in places.load(slug):
        typer.echo(f"  {p['name']} ({p['kind']}): {p['lat']:.4f}, {p['lon']:.4f} [{p['source']}]")
    typer.echo(f"wrote {out}: check the pins at review")


@app.command("story")
def story_cmd(
    question_id: Annotated[str, typer.Argument(help="A question id from the questions table.")],
    slug: Annotated[str | None, typer.Option(help="Entry slug; defaults to the point id.")] = None,
    take_over_draft: Annotated[
        bool, typer.Option(help="Replace another question's entry under this slug if it is still a draft.")
    ] = False,
    refresh: Annotated[bool, typer.Option(help="Redo planning, sourcing and drafting even if done before.")] = False,
    reader: Reader = None,
) -> None:
    """Plan, source, read, write, verify, repair, close gaps and review one story; a rerun skips finished steps."""
    import time

    from atlas import dig, draft, entries, gaps, lint, llm, notes, read
    from atlas import plan as plans
    from atlas.http import Http

    db.init()
    try:
        with db.connect() as con:
            question = dig.load(con, question_id)
            story_plan = plans.make_plan(con, question, refresh=refresh)
            typer.echo(f"plan: {len(plans.question_ids(story_plan))} questions")
            if refresh or not (db.data_dir() / "workbench" / "research" / f"{question.id}.json").exists():
                started = time.monotonic()

                def progress(n: int, total: int, kept: int) -> None:
                    typer.echo(f"  read {n}/{total} pages: {kept} claims, {time.monotonic() - started:.0f} s")

                result = read.research_question(
                    con,
                    question,
                    story_plan,
                    http=Http(cache_dir=db.data_dir() / "cache" / "http"),
                    progress=progress,
                )
                typer.echo(f"sources: {result['claims']} claims from {result['pages']} pages")
            _scenes(con, question, refresh=refresh)
            path = draft.write_story(
                con, question, story_plan, slug=slug, refresh=refresh, take_over_draft=take_over_draft
            )
            typer.echo(f"draft: {path}")
            entry = entries.get(con, path.stem.removesuffix(".regenerated"))
            _visit(con, question, entry.slug, refresh=refresh)
            for note in notes.write_notes(con, entry.slug):
                typer.echo(f"note: {note}")
                if note.get("new"):
                    gaps.close(con, f"note-{note['slug']}", http=None)
                    _settle(con, f"note-{note['slug']}")
            entry = entries.get(con, entry.slug)
            problems = lint.lint(
                entry.path.read_text(),
                _place_names(con, entry.question_id, entry.point_id),
                _known_refs(con, entry.question_id, entry.point_id),
            )
            errors = sum(p.level == "error" for p in problems)
            typer.echo(f"lint: {errors} errors, {len(problems) - errors} warnings")
            _close(con, entry.slug)
            _settle(con, entry.slug)
            typer.echo(f"status: {entries.refresh(con, entry.slug)}")
    except llm.ClaudeLimit as e:
        typer.echo(f"Claude usage window is full ({e}). Run the same command later: finished steps are cached.")
        raise typer.Exit(2) from e


def _question_id(con, name: str) -> str:
    """A question id, or the question behind an entry's slug."""
    row = con.execute("SELECT question_id FROM entries WHERE slug = ?", [name]).fetchone()
    return row[0] if row else name


def _scenes(con, question, *, pages=None, refresh: bool = False) -> None:
    import time

    from atlas import scenes
    from atlas.http import Http

    started = time.monotonic()

    def progress(n: int, total: int, kept: int) -> None:
        typer.echo(f"  scenes: read {n}/{total} pages: {kept} scenes, {time.monotonic() - started:.0f} s")

    http = Http(cache_dir=db.data_dir() / "cache" / "http")
    done = scenes.collect(con, question, http=http, pages=pages, refresh=refresh, progress=progress)
    typer.echo(f"scenes: {done['scenes']} ({done['new']} new, {len(done['rejected'])} rejected)")


@app.command("scenes")
def scenes_cmd(
    name: Annotated[str, typer.Argument(help="Question id or entry slug.")],
    url: Annotated[list[str] | None, typer.Option(help="Read this page instead of searching; repeat for more.")] = None,
    look_for: Annotated[str, typer.Option(help="With --url and a long book: words that lead to the scene.")] = "",
    add: Annotated[
        str | None, typer.Option(help="JSON file of hand-found scenes: claim, quote, title, url, source_kind.")
    ] = None,
    refresh: Annotated[bool, typer.Option(help="Search again even if scenes are stored.")] = False,
    reader: Reader = None,
) -> None:
    """Collect eyewitness scenes (s001...): Claude searches, gemma reads, code checks every quote on its page."""
    import json
    from pathlib import Path

    from atlas import dig, llm, read, scenes
    from atlas.http import Http

    db.init()
    try:
        with db.connect() as con:
            question = dig.load(con, _question_id(con, name))
            if add:
                found = [scenes.Added(**row) for row in json.loads(Path(add).read_text())]
                done = scenes.add(con, question.id, found, Http(cache_dir=db.data_dir() / "cache" / "http"))
                for r in done["rejected"]:
                    typer.echo(f"  rejected ({r['reason']}, {r['score']:.0f}): {r['quote'][:90]}")
                typer.echo(f"scenes: {done['scenes']} ({done['new']} new)")
                return
            words = [w.strip() for w in look_for.split(",") if w.strip()]
            pages = [read.Page(url=u, look_for=words) for u in url] if url else None
            _scenes(con, question, pages=pages, refresh=refresh)
    except llm.ClaudeLimit as e:
        typer.echo(f"Claude usage window is full ({e}). Run the same command later: finished steps are cached.")
        raise typer.Exit(2) from e


@app.command("facts")
def facts_cmd(
    name: Annotated[str, typer.Argument(help="Question id or entry slug.")],
    ids: Annotated[str, typer.Option(help="Show these claims with their passages, e.g. r012,s003.")] = "",
) -> None:
    """Print what a story may be written from: scenes, checked claims and data facts, or the passages behind some."""
    from atlas import dig, draft, verify, workbench

    with db.connect() as con:
        question_id = _question_id(con, name)
        if ids:
            typer.echo(verify.evidence_for(con, question_id, [i.strip() for i in ids.split(",")]))
            return
        question = dig.load(con, question_id)
        for prefix, title in (("s", "Scenes"), ("r", "Claims"), ("g", "Claims found later"), ("v", "For visitors")):
            sheet, _ = draft.fact_sheet(con, question_id, {}, prefix=prefix)
            typer.echo(f"## {title}\n" + sheet.removeprefix("context and glosses:\n"))
        for fact_id, text in workbench.facts_for(con, workbench.point_for(question)):
            typer.echo(f"[c:{draft.fact_marker(fact_id)}] {text}")


@app.command("whys")
def whys_cmd(slug: Annotated[str, typer.Argument(help="Entry slug; its front matter lists the whys.")]) -> None:
    """Can a reader who has only the story answer each of its whys with the cause? Records what stays open."""
    import yaml

    from atlas import draft, entries, lint

    db.init()
    with db.connect() as con:
        entry = entries.get(con, slug)
        text = entry.path.read_text()
        front, body = lint.split_entry(text)
        whys = front.get("whys") or []
        if not whys:
            raise typer.BadParameter(f"{slug} has no whys in its front matter")
        story = draft.plain_entry(text).split(f"## {draft.QUESTIONS}")[0].strip()
        left = draft.unanswered(con, slug, story, whys)
        front["whys_left"] = [why for why, _ in left]
        entry.path.write_text(
            "---\n" + yaml.safe_dump(front, sort_keys=False, allow_unicode=True, width=1000) + "---\n" + body
        )
    for why, answer in left:
        typer.echo(f"  {answer.grade}: {why} -> {answer.answer}")
    typer.echo(f"whys: {len(whys) - len(left)} of {len(whys)} answered in full")


@app.command("gaps")
def gaps_cmd(
    slug: Annotated[str, typer.Argument(help="Entry slug.")],
    url: Annotated[list[str] | None, typer.Option(help="A page to read for the gaps as well; repeat for more.")] = None,
    reader: Reader = None,
) -> None:
    """Verify, repair and close gaps in a finished draft (reading extra pages if given); report what is left."""
    from atlas import entries, llm, verify

    db.init()
    try:
        with db.connect() as con:
            _close(con, slug, url, reuse=verify.latest_results(con, slug))
            typer.echo(f"status: {entries.refresh(con, slug)}")
            _inbox(con)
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

    db.init()
    with db.connect() as con:
        path = verify.verify(con, slug, refresh=refresh)
        status = entries.refresh(con, slug)
        _inbox(con)
    typer.echo(f"verify report: {path}\nstatus: {status}")


def _settle(con, slug: str) -> None:
    from atlas import settle

    done = settle.settle(con, slug)
    typer.echo(f"settled {slug}: " + ", ".join(f"{n} {what}" for what, n in done.items()).replace("_", " "))


@app.command("settle")
def settle_cmd(slugs: Annotated[list[str], typer.Argument(help="Entry slugs.")]) -> None:
    """Check with both checkers and settle every dispute; only real decisions are left for the review page."""
    from atlas import llm

    db.init()
    try:
        with db.connect() as con:
            for slug in slugs:
                _settle(con, slug)
            _inbox(con)
    except llm.ClaudeLimit as e:
        typer.echo(f"Claude usage window is full ({e}). Run the same command later: finished steps are cached.")
        raise typer.Exit(2) from e


@app.command("eval")
def eval_cmd(
    name: Annotated[str, typer.Argument(help="recall, precision, sensitivity or runtime.")],
    slug: Annotated[str, typer.Option(help="Gold slug, e.g. kuttanad.")] = "kuttanad",
    question_id: Annotated[str, typer.Option(help="Dug question id; default gold-<slug>.")] = "",
) -> None:
    """Run one eval and write its result to evals/results/."""
    from atlas import evals

    question_id = question_id or f"gold-{slug}"
    db.init()
    with db.connect() as con:
        if name == "recall":
            result = evals.claim_recall(con, slug, question_id)
            summary = f"recall {result['recall_found']:.0%} found, {result['recall_cited']:.0%} cited"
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
            from atlas import inbox

            inbox.mark_reviewed(slug, entries.get(con, slug).content_hash)
            _inbox(con)
        except entries.StatusError as error:
            typer.echo(str(error), err=True)
            raise typer.Exit(1) from error
    typer.echo(f"{slug} approved")


@app.command("views")
def views_cmd(slugs: Annotated[list[str] | None, typer.Argument(help="Entry slugs; none means all.")] = None) -> None:
    """Cut the satellite photos named in site/src/panels.json out of their Sentinel-2 scenes."""
    from atlas import views

    for path in views.make(slugs or []):
        typer.echo(f"wrote {path}")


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
            _inbox(con)
        except entries.StatusError as error:
            typer.echo(str(error), err=True)
            raise typer.Exit(1) from error
    typer.echo("wrote " + ", ".join(map(str, paths)))


def _inbox(con) -> None:
    from atlas import inbox

    typer.echo(f"to review: {inbox.build(con) / 'README.md'}")


@app.command("inbox")
def inbox_cmd(
    prs: Annotated[
        bool, typer.Option(help="Also update and close the open review PRs; new ones open only for --only.")
    ] = False,
    only: Annotated[
        list[str] | None, typer.Option(help="With --prs: open or update only this entry's PR; repeat for more.")
    ] = None,
) -> None:
    """Rewrite to-review/: one page per entry with what is left to decide, and an index."""
    from atlas import entries, inbox

    with db.connect() as con:
        for (slug,) in con.execute("SELECT slug FROM entries ORDER BY slug").fetchall():
            entries.refresh(con, slug)
        _inbox(con)
    if prs:
        for line in inbox.sync_prs(only):
            typer.echo(line)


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
    included_only: Annotated[
        bool, typer.Option(help="Only add the season's include list to the shortlist; keep the rest as it is.")
    ] = False,
) -> None:
    """Shortlist the season's hotspots and enrich them (Wikipedia leads, image licence, OSM, OpenAlex)."""
    from atlas import season
    from atlas.http import Http

    http = Http(cache_dir=db.data_dir() / "cache" / "http")
    with db.connect() as con:
        shortlisted = season.build(
            con,
            season_id,
            http,
            overpass=overpass,
            included_only=included_only,
            progress=lambda n, total: typer.echo(f"  {n}/{total}", err=True),
        )
    typer.echo(f"{season_id}: {shortlisted} hotspots shortlisted")


@app.command("questions")
def questions_cmd(
    season_id: Annotated[str, typer.Argument(help="A season id, e.g. s01.")],
    limit: Annotated[int | None, typer.Option(help="Only the top N shortlisted hotspots.")] = None,
    qid: Annotated[str | None, typer.Option(help="Only this shortlisted hotspot (a Wikidata id).")] = None,
) -> None:
    """Write 1-5 question cards per shortlisted hotspot, drop near-duplicates, score them."""
    from atlas import questions

    def progress(n: int, total: int, made: int, dropped: int) -> None:
        typer.echo(f"  {n}/{total} hotspots, {made} cards, {dropped} duplicates dropped", err=True)

    with db.connect() as con:
        made, dropped = questions.generate(con, season_id, limit=limit, qid=qid, progress=progress)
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
