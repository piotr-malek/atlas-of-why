import re
from pathlib import Path

import duckdb

from atlas import config, db, dig


def workbench() -> Path:
    return db.data_dir() / "workbench"


def point_for(question: dig.Question) -> str | None:
    slug = re.sub(r"[^a-z0-9]+", "-", question.place.lower()).strip("-")
    for point in config.points():
        if f"{slug}-".startswith(f"{point.id}-") or question.place.lower() in point.name.lower():
            return point.id
    return None


def facts_for(con: duckdb.DuckDBPyConnection, point_id: str | None) -> list[tuple[str, str]]:
    if not point_id:
        return []
    return con.execute("SELECT id, text FROM data_facts WHERE point_id = ? ORDER BY id", [point_id]).fetchall()
