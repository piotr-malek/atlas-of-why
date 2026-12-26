import json
import re
import subprocess
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import urlparse

import duckdb
import yaml

from atlas import advice, config, db, draft, lint
from atlas.draft import content_hash
from atlas.verify import overrides

FACT_SOURCES = {
    "climate_year": (
        "ERA5 daily climate via Open-Meteo (CC BY 4.0), Copernicus",
        "https://open-meteo.com/en/docs/historical-weather-api",
    ),
    "river_pulse": (
        "GloFAS v4 river discharge via Open-Meteo (CC BY 4.0), Copernicus",
        "https://open-meteo.com/en/docs/flood-api",
    ),
    "seen_from_space": (
        "Copernicus Sentinel-2 L2A (modified Copernicus Sentinel data)",
        "https://registry.opendata.aws/sentinel-2-l2a-cogs/",
    ),
    "surface_water_seasonality": (
        "JRC Global Surface Water (Source: EC JRC/Google)",
        "https://global-surface-water.appspot.com/",
    ),
}


class StatusError(Exception):
    pass


@dataclass(frozen=True)
class Entry:
    slug: str
    question_id: str | None
    point_id: str | None
    status: str
    path: Path
    content_hash: str | None
    verified_hash: str | None
    approved_hash: str | None


def get(con: duckdb.DuckDBPyConnection, slug: str) -> Entry:
    row = con.execute(
        "SELECT slug, question_id, point_id, status, path, content_hash, verified_hash, approved_hash "
        "FROM entries WHERE slug = ?",
        [slug],
    ).fetchone()
    if not row:
        raise KeyError(f"no entry {slug}")
    return Entry(row[0], row[1], row[2], row[3], db.data_dir() / row[4], row[5], row[6], row[7])


def _move(con: duckdb.DuckDBPyConnection, entry: Entry, to: str, digest: str, reason: str) -> None:
    con.execute("UPDATE entries SET status = ?, content_hash = ? WHERE slug = ?", [to, digest, entry.slug])
    con.execute(
        "INSERT INTO entry_events (slug, from_status, to_status, content_hash, reason) VALUES (?, ?, ?, ?, ?)",
        [entry.slug, entry.status, to, digest, reason],
    )


PUBLISHABLE = ("approved", "published", "re-verify")  # re-verify: approved text whose source link changed


def open_unsupported(con: duckdb.DuckDBPyConnection, slug: str, digest: str) -> int | None:
    row = con.execute("SELECT path FROM verify_reports WHERE slug = ? AND content_hash = ?", [slug, digest]).fetchone()
    if not row:
        return None
    results = json.loads((db.data_dir() / row[0]).with_suffix(".json").read_text())
    written = overrides(slug)
    return sum(1 for r in results if r["verdict"] in ("unsupported", "partly") and r["key"] not in written)


def refresh(con: duckdb.DuckDBPyConnection, slug: str) -> str:
    """Recompute an entry's status from its file, its verify report and its overrides [C34]."""
    entry = get(con, slug)
    digest = content_hash(entry.path.read_text())
    if entry.status == "re-verify" and digest == entry.content_hash:
        return entry.status
    if digest != entry.content_hash:
        _move(con, entry, "edited", digest, "file changed")
        entry = get(con, slug)
    if entry.status in ("approved", "published") and digest == entry.approved_hash:
        return entry.status
    open_items = open_unsupported(con, slug, digest)
    if open_items == 0 and entry.status not in ("verified",):
        _move(con, entry, "verified", digest, "verify report clean or every open sentence has an override")
        con.execute("UPDATE entries SET verified_hash = ? WHERE slug = ?", [digest, slug])
    return get(con, slug).status


def approve(con: duckdb.DuckDBPyConnection, slug: str, *, read_sensitivity: bool, now: datetime) -> None:
    status = refresh(con, slug)
    entry = get(con, slug)
    if status != "verified":
        raise StatusError(f"{slug} is {status}; it must be verified for its current text before approval")
    front, _ = lint.split_entry(entry.path.read_text())
    if front.get("sensitivity") == "high" and not read_sensitivity:
        raise StatusError(f"{slug} is high sensitivity: read its note, then approve with --read-sensitivity")
    point = next((p for p in config.points() if p.id == entry.point_id), None)
    if point:
        effect = advice.effect(con, slug, point.country, now)
        if not effect.go_with_locals and "decision" in effect.reason:
            raise StatusError(f"travel advice: {effect.reason} (atlas advice {point.country} --entry {slug} ...)")
    _move(con, entry, "approved", entry.content_hash, "approved")
    con.execute("UPDATE entries SET approved_hash = ? WHERE slug = ?", [entry.content_hash, slug])


def _claims_for(con: duckdb.DuckDBPyConnection, question_id: str, ref: str) -> list[dict]:
    rows = con.execute(
        """
        SELECT cl.id, cl.text, cl.source_span, cl.quote_en, s.title, s.url, s.family, s.oldid, s.lang,
               s.fetched_at, s.wayback_url
        FROM claims AS cl
        JOIN chunks AS ch ON ch.id = cl.chunk_id
        JOIN sources AS s ON s.id = ch.source_id
        WHERE cl.group_id = ?
        ORDER BY cl.relevance DESC, cl.id
        """,
        [f"{question_id}:{ref}"],
    ).fetchall()
    names = config.source_titles()
    return [
        {
            "claim_id": r[0],
            "claim": r[1],
            "quote": r[2],
            "quote_en": r[3],
            "source": {
                "title": names["titles"].get(r[5], r[4]),
                "url": names["links"].get(r[5], r[5]),
                "family": r[6],
                "oldid": r[7],
                "lang": r[8],
                "accessed": r[9].date().isoformat() if r[9] else None,
                "archived_url": r[10],
            },
        }
        for r in rows
    ]


def source_title(title: str | None, url: str) -> str:
    """The title readers see: an override, or a Wikipedia article named with its wiki."""
    names = config.source_titles()
    if url in names["titles"]:
        return names["titles"][url]
    host = urlparse(url).hostname or ""
    if wiki := re.match(r"([a-z-]+)\.(wikipedia|wikivoyage)\.org$", host):
        bare = re.sub(r"\s*(?:[–-]\s*Wiki(?:pedia|voyage)|\(Wiki(?:pedia|voyage)\))$", "", title or "").strip()
        bare = names["wikipedia_titles"].get(bare, bare) or url
        lang = "" if wiki[1] == "en" else names["languages"].get(wiki[1], wiki[1]) + " "
        return f"{bare} ({lang}{wiki[2].capitalize()})"
    return title or url


def collapse_questions(body: str) -> str:
    """The site shows each reader question folded: a details block the reader opens."""
    heading = f"## {draft.QUESTIONS}"
    if heading not in body:
        return body
    before, after = body.split(heading, 1)
    folds = []
    for para in (p.strip() for p in after.strip().split("\n\n")):
        if m := re.match(r"\*\*(.+?)\*\*\s*(.*)", para, flags=re.S):
            question, answer = m.group(1).strip(), m.group(2).strip()
            folds.append(f'<details class="qa">\n<summary>{question}</summary>\n\n{answer}\n\n</details>')
        elif para:
            folds.append(para)
    return f'{before}<section class="questions" id="ask">\n\n{heading}\n\n' + "\n\n".join(folds) + "\n\n</section>"


def build(
    con: duckdb.DuckDBPyConnection, slug: str, today: date, first_published: str | None = None
) -> tuple[str, dict]:
    """Turn an approved entry into the site file (markers → numbered footnotes) and its public claims file."""
    entry = get(con, slug)
    front, body = lint.split_entry(entry.path.read_text())
    numbers: dict[str, int] = {}
    notes: list[str] = []
    claims_out: list[dict] = []
    sources: dict[str, dict] = {}

    def footnote(ref: str) -> str:
        if ref not in numbers:
            numbers[ref] = len(numbers) + 1
            if ref.startswith("d."):
                fact_id = ref[2:].replace(".", ":", 1)
                row = con.execute("SELECT text, dataset, as_of FROM data_facts WHERE id = ?", [fact_id]).fetchone()
                title, url = FACT_SOURCES.get(row[1] if row else "", ("dataset", "https://open-meteo.com/"))
                notes.append(f"[^{numbers[ref]}]: {title}, as of {row[2] if row else '?'}. <{url}>")
                sources.setdefault(
                    url, {"title": title, "url": url, "family": "dataset", "accessed": today.isoformat()}
                )
                claims_out.append({"ref": ref, "data_fact": fact_id, "text": row[0] if row else None})
            else:
                claims = _claims_for(con, entry.question_id, ref)
                parts = []
                for c in claims:
                    src = c["source"]
                    url = src["url"]
                    title = source_title(src["title"], url)
                    sources.setdefault(
                        url,
                        {
                            k: v
                            for k, v in {
                                "title": title,
                                "url": url,
                                "archived_url": src["archived_url"],
                                "family": src["family"],
                                "accessed": src["accessed"] or today.isoformat(),
                            }.items()
                            if v
                        },
                    )
                    quote = " ".join(c["quote"].split())
                    gloss = f' (machine translation: "{c["quote_en"]}")' if c["quote_en"] else ""
                    parts.append(f'{title}: "{quote}"{gloss} <{url}>')
                notes.append(
                    f"[^{numbers[ref]}]: " + " · ".join(dict.fromkeys(parts))
                    if parts
                    else f"[^{numbers[ref]}]: (no source)"
                )
                claims_out.append({"ref": ref, "group_id": f"{entry.question_id}:{ref}", "claims": claims})
        return f"[^{numbers[ref]}]"

    def replace(match: re.Match) -> str:
        return "".join(footnote(r.strip()) for r in match.group(1).split(",") if r.strip())

    body = re.sub(rf"\A\s*## {draft.SECTIONS['opening']}\s*\n", "", body)
    marked = lint.MARKER.sub(replace, body).rstrip()
    if front.get("notice"):
        front["notice"] = [lint.MARKER.sub(replace, n) for n in front["notice"]]
    if front.get("visit"):
        front["visit"] = {k: lint.MARKER.sub(replace, v) for k, v in front["visit"].items()}
    out_body = collapse_questions(marked) + "\n\n" + "\n".join(notes) + "\n"
    out_body = re.sub(r"\]\(note:([a-z0-9-]+)\)", r"](../../notes/\1/)", out_body)
    if front.get("kind") == "note":
        out_body = out_body.replace("## Note\n\n", "", 1)
    place = (
        con.execute("SELECT half, basin_id FROM mart_entry_place WHERE point_id = ?", [entry.point_id]).fetchone()
        if _has_table(con, "mart_entry_place")
        else None
    )
    site_front = {k: v for k, v in front.items() if k not in ("question_id", "angle", "draft_run", "visit_run")}
    site_front.update(
        {
            "half": place[0] if place else site_front.get("half", "indian_ocean"),
            "basin_id": str(place[1]) if place and place[1] else None,
            "sources": list(sources.values())
            or [
                {
                    "title": "Atlas of Why",
                    "url": "https://piotr-malek.github.io/atlas-of-why/",
                    "family": "other",
                    "accessed": today.isoformat(),
                }
            ],
            "published": front.get("published") or first_published or today.isoformat(),
            "last_verified": today.isoformat(),
        }
    )
    site_front = {k: v for k, v in site_front.items() if v is not None}
    if front.get("kind") == "note":
        site_front = {k: site_front[k] for k in ("title", "sources", "published", "last_verified")}
    text = "---\n" + yaml.safe_dump(site_front, sort_keys=False, allow_unicode=True, width=1000) + "---\n" + out_body
    claims_file = {
        "slug": slug,
        "title": front.get("title"),
        "question_id": entry.question_id,
        "content_hash": entry.approved_hash,
        "published": site_front["published"],
        "citations": claims_out,
    }
    return text, claims_file


def _has_table(con: duckdb.DuckDBPyConnection, name: str) -> bool:
    return bool(
        con.execute("SELECT count(*) FROM information_schema.tables WHERE table_name = ?", [name]).fetchone()[0]
    )


def publish(
    con: duckdb.DuckDBPyConnection, slug: str, *, out: Path | None, wayback: bool, push: bool, today: date | None = None
) -> list[Path]:
    """Write the site entry and claims/<slug>.json. Without out, writes into the repo; push commits and pushes."""
    refresh(con, slug)
    entry = get(con, slug)
    if entry.status not in PUBLISHABLE or entry.content_hash != entry.approved_hash:
        raise StatusError(f"{slug} is {entry.status}; approve its current text first")
    today = today or datetime.now(UTC).date()
    root = out or config.ROOT
    claims_path = root / "claims" / f"{slug}.json"
    live = json.loads(claims_path.read_text()) if claims_path.exists() else {}
    text, claims_file = build(con, slug, today, live.get("published"))
    note = slug.startswith("note-")
    folder = "notes" if note else "stories"
    site_path = root / "site" / "src" / "content" / folder / f"{slug.removeprefix('note-')}.md"
    linked = [] if note else re.findall(r"\]\(note:([a-z0-9-]+)\)", entry.path.read_text())
    for name in dict.fromkeys(linked):
        note_entry = get(con, f"note-{name}")
        if note_entry.status not in PUBLISHABLE or note_entry.content_hash != note_entry.approved_hash:
            raise StatusError(f"{slug} links note-{name}, which is {note_entry.status}; approve the note first")
    for path in (site_path, claims_path):
        path.parent.mkdir(parents=True, exist_ok=True)
    site_path.write_text(text)
    claims_path.write_text(json.dumps(claims_file, ensure_ascii=False, indent=1) + "\n")
    if wayback:
        from atlas.http import Http

        http = Http()
        for url in {c["source"]["url"] for cit in claims_file["citations"] for c in cit.get("claims", [])}:
            if "wikipedia.org" in url:
                continue
            try:
                http.get(f"https://web.archive.org/save/{url}", cache=False, retries=0, timeout_s=60)
            except Exception as error:
                print(f"wayback failed for {url}: {error}")
    paths = [site_path, claims_path]
    if not note:
        from atlas import places

        if pins := places.load(slug):
            places_path = root / "site" / "src" / "places.json"
            current = json.loads(places_path.read_text()) if places_path.exists() else {}
            current[slug] = [{k: p[k] for k in ("name", "lat", "lon")} for p in pins]
            places_path.write_text(json.dumps(dict(sorted(current.items())), ensure_ascii=False, indent=1) + "\n")
            paths.append(places_path)
    for name in dict.fromkeys(linked):
        paths += publish(con, f"note-{name}", out=out, wayback=wayback, push=False, today=today)
    if out is None:
        _move(con, entry, "published", entry.content_hash, "published")
        con.execute("UPDATE entries SET published_at = ? WHERE slug = ?", [datetime.now(UTC), slug])
        if push:
            subprocess.run(["git", "add", *map(str, paths)], cwd=config.ROOT, check=True)
            subprocess.run(["git", "commit", "-m", f"Publish {slug}"], cwd=config.ROOT, check=True)
            subprocess.run(["git", "push"], cwd=config.ROOT, check=True)
    return paths
