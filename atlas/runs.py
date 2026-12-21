import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import duckdb


def input_hash(*parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:24]


@dataclass
class RunResult:
    output: object
    run_id: int
    cached: bool
    prompt_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None


def find(
    con: duckdb.DuckDBPyConnection, step: str, entity: str, key: str, prompt_version: str | None, model: str | None
) -> tuple[int, object] | None:
    row = con.execute(
        """
        SELECT id, output
        FROM runs
        WHERE step = ? AND entity = ? AND input_hash = ? AND status = 'ok'
          AND prompt_version IS NOT DISTINCT FROM ? AND model IS NOT DISTINCT FROM ?
        ORDER BY id DESC
        LIMIT 1
        """,
        [step, entity, key, prompt_version, model],
    ).fetchone()
    return (row[0], json.loads(row[1]) if row[1] is not None else None) if row else None


def record(
    con: duckdb.DuckDBPyConnection,
    *,
    step: str,
    entity: str,
    key: str,
    prompt_version: str | None,
    model: str | None,
    status: str,
    started_at: datetime,
    duration_s: float,
    prompt_tokens: int | None = None,
    output_tokens: int | None = None,
    output: object = None,
    error: str | None = None,
    cost_usd: float | None = None,
) -> int:
    return con.execute(
        """
        INSERT INTO runs (step, entity, input_hash, prompt_version, model, status, started_at, duration_s,
                          prompt_tokens, output_tokens, output, error, cost_usd)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        RETURNING id
        """,
        [
            step,
            entity,
            key,
            prompt_version,
            model,
            status,
            started_at,
            duration_s,
            prompt_tokens,
            output_tokens,
            json.dumps(output) if output is not None else None,
            error,
            cost_usd,
        ],
    ).fetchone()[0]


def run_once(
    con: duckdb.DuckDBPyConnection,
    *,
    step: str,
    entity: str,
    key: str,
    prompt_version: str | None,
    model: str | None,
    work: Callable[[], tuple],
    refresh: bool = False,
) -> RunResult:
    if not refresh:
        hit = find(con, step, entity, key, prompt_version, model)
        if hit:
            return RunResult(output=hit[1], run_id=hit[0], cached=True)
    started = datetime.now(UTC).replace(tzinfo=None)
    t0 = time.monotonic()
    try:
        output, prompt_tokens, output_tokens, *rest = work()
        cost_usd = rest[0] if rest else None
    except Exception as e:
        record(
            con,
            step=step,
            entity=entity,
            key=key,
            prompt_version=prompt_version,
            model=model,
            status="error",
            started_at=started,
            duration_s=time.monotonic() - t0,
            error=f"{type(e).__name__}: {e}"[:2000],
        )
        raise
    run_id = record(
        con,
        step=step,
        entity=entity,
        key=key,
        prompt_version=prompt_version,
        model=model,
        status="ok",
        started_at=started,
        duration_s=time.monotonic() - t0,
        prompt_tokens=prompt_tokens,
        output_tokens=output_tokens,
        output=output,
        cost_usd=cost_usd,
    )
    return RunResult(output, run_id, False, prompt_tokens, output_tokens, cost_usd)
