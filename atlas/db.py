import os
import re
from importlib import resources
from pathlib import Path

import duckdb

from atlas import config


def data_dir() -> Path:
    path = Path(os.environ.get("ATLAS_DATA_DIR", config.ROOT / "data"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return data_dir() / "atlas.duckdb"


def connect(path: Path | None = None) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(path or db_path()))


def migrations() -> list[tuple[int, str, str]]:
    found = []
    for item in resources.files("atlas.migrations").iterdir():
        match = re.fullmatch(r"(\d{3})_(\w+)\.sql", item.name)
        if match:
            found.append((int(match.group(1)), match.group(2), item.read_text()))
    return sorted(found)


def applied(con: duckdb.DuckDBPyConnection) -> set[int]:
    con.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations "
        "(version INTEGER PRIMARY KEY, name VARCHAR, applied_at TIMESTAMP DEFAULT current_timestamp)"
    )
    return {row[0] for row in con.execute("SELECT version FROM schema_migrations").fetchall()}


def migrate(con: duckdb.DuckDBPyConnection) -> list[str]:
    done = applied(con)
    ran = []
    for version, name, sql in migrations():
        if version in done:
            continue
        con.execute("BEGIN")
        try:
            con.execute(sql)
            con.execute("INSERT INTO schema_migrations (version, name) VALUES (?, ?)", [version, name])
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        ran.append(f"{version:03d}_{name}")
    return ran


def load_reference(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("BEGIN")
    con.execute("DELETE FROM countries")
    con.executemany(
        "INSERT INTO countries VALUES (?, ?, ?, ?, ?)",
        [[c.iso2, c.qid, c.name, c.region, c.wikis] for c in config.scope().countries],
    )
    con.execute("DELETE FROM forces")
    con.executemany(
        "INSERT INTO forces VALUES (?, ?, ?, ?)", [[f.id, f.layer, f.name, f.summary] for f in config.forces()]
    )
    con.execute("DELETE FROM seasons")
    con.executemany(
        "INSERT INTO seasons VALUES (?, ?, ?, ?)",
        [[s.id, s.name, s.half, s.theme] for s in map(config.season, config.season_ids())],
    )
    con.execute("COMMIT")


def init(path: Path | None = None) -> list[str]:
    with connect(path) as con:
        ran = migrate(con)
        load_reference(con)
    return ran


def table_counts(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    tables = [
        row[0]
        for row in con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main' ORDER BY 1"
        ).fetchall()
    ]
    return {t: con.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in tables}
