import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import duckdb

from atlas import config, databranch

POINTS_FILE = "config/points.yaml"


@dataclass
class SyncResult:
    commit: str
    marts: dict[str, int]
    facts: int
    points: int
    not_fresh: list[str]
    points_pushed: str | None


def pull(checkout: Path, remote_url: str) -> str:
    if (checkout / ".git").exists():
        databranch.git(checkout, "fetch", "-q", "--depth", "1", "origin", databranch.BRANCH)
        databranch.git(checkout, "reset", "-q", "--hard", f"origin/{databranch.BRANCH}")
    else:
        subprocess.run(
            [
                "git",
                "clone",
                "-q",
                "--depth",
                "1",
                "--single-branch",
                "--branch",
                databranch.BRANCH,
                remote_url,
                str(checkout),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    return databranch.git(checkout, "rev-parse", "--short", "HEAD").stdout.strip()


def load_marts(con: duckdb.DuckDBPyConnection, checkout: Path) -> dict[str, int]:
    loaded = {}
    for path in sorted((checkout / "marts").glob("*.parquet")):
        name = path.stem
        if not name.replace("_", "").isalnum():
            continue
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM read_parquet('{path}')")
        loaded[name] = con.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
    return loaded


def load_facts(con: duckdb.DuckDBPyConnection) -> int:
    tables = {row[0] for row in con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
    if "mart_entry_facts" not in tables:
        return 0
    con.execute("DELETE FROM data_facts")
    con.execute(
        "INSERT INTO data_facts (id, point_id, text, dataset, as_of) "
        "SELECT fact_id, point_id, text, dataset, as_of FROM mart_entry_facts"
    )
    return con.execute("SELECT count(*) FROM data_facts").fetchone()[0]


def load_points(con: duckdb.DuckDBPyConnection, points: list[config.Point]) -> int:
    con.execute("DELETE FROM points")
    for p in points:
        con.execute(
            "INSERT INTO points VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                p.id,
                p.pin.lat,
                p.pin.lon,
                p.river.lat if p.river else None,
                p.river.lon if p.river else None,
                json.dumps({"km": p.aoi_km}),
                json.dumps([v.model_dump() for v in p.viewpoints]),
                json.dumps({"water": p.water, "name": p.name, "country": p.country}),
            ],
        )
    return len(points)


def not_fresh(checkout: Path) -> list[str]:
    path = checkout / "freshness.json"
    if not path.exists():
        return []
    sources = json.loads(path.read_text())["sources"]
    return [f"{s['source']} {s['status']}" for s in sources if s["status"] in ("warn", "error")]


def push_points(repo: Path) -> str | None:
    if not databranch.git(repo, "status", "--porcelain", "--", POINTS_FILE).stdout.strip():
        return None
    branch = databranch.git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if branch != "main":
        raise RuntimeError(f"{POINTS_FILE} changed, but the repo is on {branch}, not main")
    databranch.git(repo, "fetch", "-q", "origin", "main")
    if databranch.git(repo, "rev-list", "--count", "origin/main..HEAD").stdout.strip() != "0":
        raise RuntimeError(f"{POINTS_FILE} changed, but main has unpushed commits: push them first")
    databranch.git(repo, "commit", "-q", "-m", "Register points", "--", POINTS_FILE)
    databranch.git(repo, "push", "-q", "origin", "HEAD:main")
    return databranch.git(repo, "rev-parse", "--short", "HEAD").stdout.strip()


def mark_reverify(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Published entries whose source watch found a quote gone or a page dead move to re-verify."""
    tables = {r[0] for r in con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
    if "mart_entry_verified" not in tables:
        return []
    slugs = [
        r[0]
        for r in con.execute(
            """
            SELECT e.slug
            FROM entries AS e
            JOIN mart_entry_verified AS v ON v.slug = e.slug
            WHERE e.status = 'published' AND v.missing > 0
            """
        ).fetchall()
    ]
    for slug in slugs:
        con.execute("UPDATE entries SET status = 're-verify' WHERE slug = ?", [slug])
        con.execute(
            "INSERT INTO entry_events (slug, from_status, to_status, reason) VALUES (?, 'published', 're-verify', ?)",
            [slug, "source watch: a cited quote is missing"],
        )
    return slugs


def clear_reverify(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Entries still on their approved text go back to published once no quote is missing."""
    tables = {r[0] for r in con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
    if "mart_entry_verified" not in tables:
        return []
    rows = con.execute(
        """
        UPDATE entries SET status = 'published'
        FROM mart_entry_verified AS v
        WHERE v.slug = entries.slug AND entries.status = 're-verify' AND v.missing = 0
          AND entries.content_hash = entries.approved_hash
        RETURNING entries.slug
        """
    ).fetchall()
    for (slug,) in rows:
        con.execute(
            "INSERT INTO entry_events (slug, from_status, to_status, reason) VALUES (?, 're-verify', 'published', ?)",
            [slug, "source watch: no cited quote is missing"],
        )
    return [slug for (slug,) in rows]


def sync(con: duckdb.DuckDBPyConnection, checkout: Path, repo: Path, *, push: bool = True) -> SyncResult:
    remote = databranch.git(repo, "remote", "get-url", "origin").stdout.strip()
    pushed = push_points(repo) if push else None
    commit = pull(checkout, remote)
    marts = load_marts(con, checkout)
    mark_reverify(con)
    clear_reverify(con)
    return SyncResult(
        commit=commit,
        marts=marts,
        facts=load_facts(con),
        points=load_points(con, config.points()),
        not_fresh=not_fresh(checkout),
        points_pushed=pushed,
    )
