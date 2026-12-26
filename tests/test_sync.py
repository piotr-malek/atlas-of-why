import json
import subprocess
from pathlib import Path

import duckdb
import pytest

from atlas import config, db, sync

FIXTURE_MARTS = Path(__file__).parent / "fixtures" / "marts"


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def remote(tmp_path):
    bare = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    work = tmp_path / "seed"
    git(tmp_path, "clone", "-q", str(bare), str(work))
    git(work, "config", "user.email", "t@example.com")
    git(work, "config", "user.name", "t")
    (work / "config").mkdir()
    (work / "config" / "points.yaml").write_text("points: []\n")
    git(work, "add", ".")
    git(work, "commit", "-q", "-m", "main")
    git(work, "push", "-q", "origin", "main")
    git(work, "checkout", "-q", "--orphan", "data")
    git(work, "rm", "-q", "-rf", ".")
    (work / "marts").mkdir()
    con = duckdb.connect()
    for name in ("mart_entry_climate", "mart_entry_facts"):
        source, target = FIXTURE_MARTS / f"{name}.json", work / "marts" / f"{name}.parquet"
        con.execute(f"COPY (SELECT * FROM read_json('{source}')) TO '{target}' (FORMAT parquet)")
    sources = [{"source": "era5", "status": "warn"}, {"source": "s2", "status": "ok"}]
    (work / "freshness.json").write_text(json.dumps({"sources": sources}))
    git(work, "add", ".")
    git(work, "commit", "-q", "-m", "data")
    git(work, "push", "-q", "origin", "data")
    return bare


@pytest.fixture
def repo(tmp_path, remote):
    clone = tmp_path / "repo"
    git(tmp_path, "clone", "-q", "--branch", "main", str(remote), str(clone))
    git(clone, "config", "user.email", "t@example.com")
    git(clone, "config", "user.name", "t")
    return clone


@pytest.fixture
def con(tmp_path):
    db.init(tmp_path / "atlas.duckdb")
    with db.connect(tmp_path / "atlas.duckdb") as connection:
        yield connection


def test_sync_clones_the_data_branch_and_loads_marts_facts_and_points(tmp_path, repo, con):
    result = sync.sync(con, tmp_path / "databranch", repo)
    assert result.marts == {"mart_entry_climate": 2, "mart_entry_facts": 6}
    assert result.facts == 6
    assert con.execute("SELECT text FROM data_facts WHERE id = 'salt-lake:climate_wettest_month'").fetchone() == (
        "July is the wettest month.",
    )
    assert result.points == len(config.points())
    assert con.execute("SELECT pin_lat FROM points WHERE point_id = 'salt-lake'").fetchone() == (22.57,)
    assert result.not_fresh == ["era5 warn"]
    assert result.points_pushed is None


def test_sync_twice_pulls_new_data_and_replaces_the_rows(tmp_path, repo, con, remote):
    sync.sync(con, tmp_path / "databranch", repo)
    seed = tmp_path / "seed"
    (seed / "freshness.json").write_text(json.dumps({"sources": []}))
    git(seed, "commit", "-q", "-am", "fresh")
    git(seed, "push", "-q", "origin", "data")
    result = sync.sync(con, tmp_path / "databranch", repo)
    assert result.not_fresh == []
    assert con.execute("SELECT count(*) FROM data_facts").fetchone() == (6,)


def test_sync_commits_and_pushes_only_the_changed_points_file(tmp_path, repo, con, remote):
    (repo / "config" / "points.yaml").write_text("points: [changed]\n")
    (repo / "other.txt").write_text("not mine\n")
    result = sync.sync(con, tmp_path / "databranch", repo)
    assert result.points_pushed
    assert git(remote, "show", "main:config/points.yaml") == "points: [changed]"
    assert git(repo, "status", "--porcelain") == "?? other.txt"


def test_sync_refuses_to_push_points_over_unpushed_commits(tmp_path, repo, con):
    (repo / "notes.txt").write_text("local\n")
    git(repo, "add", "notes.txt")
    git(repo, "commit", "-q", "-m", "local")
    (repo / "config" / "points.yaml").write_text("points: [changed]\n")
    with pytest.raises(RuntimeError, match="unpushed commits"):
        sync.sync(con, tmp_path / "databranch", repo)


def test_sync_without_push_leaves_the_points_file_alone(tmp_path, repo, con):
    (repo / "config" / "points.yaml").write_text("points: [changed]\n")
    result = sync.sync(con, tmp_path / "databranch", repo, push=False)
    assert result.points_pushed is None
    assert git(repo, "status", "--porcelain") == "M config/points.yaml"


def test_reverify_is_set_by_missing_quotes_and_cleared_when_none_is_missing(con):
    con.execute("CREATE TABLE mart_entry_verified (slug VARCHAR, missing INTEGER, all_present BOOLEAN)")
    con.execute("INSERT INTO mart_entry_verified VALUES ('bad', 2, false), ('blocked', 0, false), ('edited', 0, true)")
    for slug, status, digest in (
        ("bad", "published", "a"),
        ("blocked", "re-verify", "a"),
        ("edited", "re-verify", "changed"),
    ):
        con.execute(
            "INSERT INTO entries (slug, status, path, content_hash, approved_hash) VALUES (?, ?, 'p', ?, 'a')",
            [slug, status, digest],
        )
    assert sync.mark_reverify(con) == ["bad"]
    assert sync.clear_reverify(con) == ["blocked"]
    statuses = dict(con.execute("SELECT slug, status FROM entries").fetchall())
    assert statuses == {"bad": "re-verify", "blocked": "published", "edited": "re-verify"}
