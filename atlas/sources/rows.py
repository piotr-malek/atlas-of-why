import os
from collections.abc import Callable, Iterable
from datetime import date
from pathlib import Path

import duckdb
from pydantic import BaseModel


def write(rows: Iterable[BaseModel], path: Path, columns: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(rows, key=lambda r: r.date)
    tmp = path.with_name(path.name + ".tmp")
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.execute(f"CREATE TABLE t ({', '.join(f'{name} {kind}' for name, kind in columns.items())})")
    if ordered:
        con.executemany(
            f"INSERT INTO t VALUES ({', '.join('?' for _ in columns)})",
            [[getattr(r, name) for name in columns] for r in ordered],
        )
    con.execute(f"COPY (SELECT * FROM t ORDER BY date) TO '{tmp}' (FORMAT parquet)")
    con.close()
    os.replace(tmp, path)


def read[Row: BaseModel](path: Path, model: type[Row]) -> list[Row]:
    if not path.exists():
        return []
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    rel = con.sql(f"SELECT * FROM read_parquet('{path}') ORDER BY date")
    rows = [model(**dict(zip(rel.columns, row, strict=True))) for row in rel.fetchall()]
    con.close()
    return rows


def merge_by_year[Row: BaseModel](
    rows: list[Row], folder: Path, model: type[Row], columns: dict[str, str], name: Callable[[int], str]
) -> list[Path]:
    years: dict[int, dict[date, Row]] = {}
    for row in rows:
        years.setdefault(row.date.year, {})[row.date] = row
    paths = []
    for year in sorted(years):
        path = folder / name(year)
        merged = {r.date: r for r in read(path, model)}
        merged.update(years[year])
        write(merged.values(), path, columns)
        paths.append(path)
    return paths
