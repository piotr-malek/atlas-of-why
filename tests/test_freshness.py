from datetime import UTC, datetime, timedelta

import duckdb

from atlas import freshness

NOW = datetime(2026, 12, 14, 7, tzinfo=UTC)


def write(path, fetched, column="fetched_at"):
    path.parent.mkdir(parents=True, exist_ok=True)
    duckdb.sql(f"COPY (SELECT TIMESTAMPTZ '{fetched.isoformat()}' AS {column}) TO '{path}' (FORMAT parquet)")


def by_source(results):
    return {r.source: r for r in results}


def test_missing_sources_are_not_started_and_the_stalest_point_decides(tmp_path):
    write(tmp_path / "glofas/point=a/year=2026.parquet", NOW - timedelta(days=1))
    write(tmp_path / "glofas/point=b/year=2026.parquet", NOW - timedelta(days=9))
    results = by_source(freshness.check(tmp_path, NOW))
    assert results["era5"].status == "not started"
    assert results["glofas"].status == "warn"
    assert results["glofas"].age_days == 9.0
    assert results["glofas"].latest_fetch.startswith((NOW - timedelta(days=1)).date().isoformat())


def test_quarterly_sources_use_their_own_thresholds(tmp_path):
    write(tmp_path / "wikidata/country=IN/hotspots.parquet", NOW - timedelta(days=60))
    assert by_source(freshness.check(tmp_path, NOW))["hotspots"].status == "ok"


def test_source_checks_are_dated_by_checked_at(tmp_path):
    write(tmp_path / "sources/checks.parquet", NOW - timedelta(days=2), column="checked_at")
    assert by_source(freshness.check(tmp_path, NOW))["source_checks"].status == "ok"


def test_status_markdown_has_one_row_per_source(tmp_path):
    md = freshness.status_markdown(freshness.check(tmp_path, NOW), NOW)
    assert md.count("| weekly |") == 3 and md.count("| quarterly |") == 1
