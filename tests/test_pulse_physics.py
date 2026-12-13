import json
from pathlib import Path

from typer.testing import CliRunner

from atlas import data_cli, pulse_physics
from atlas.contracts.marts import ClimateRow, PulseRow

MARTS = Path(__file__).parent / "fixtures" / "marts"


def fixture_rows():
    pulse = [PulseRow.model_validate(r) for r in json.loads((MARTS / "mart_entry_pulse.json").read_text())]
    climate = [ClimateRow.model_validate(r) for r in json.loads((MARTS / "mart_entry_climate.json").read_text())]
    return pulse, climate


def test_monsoon_rivers_peak_a_month_after_the_wettest_month():
    found = pulse_physics.lags(*fixture_rows())
    assert [(g.point_id, g.wettest_month, g.peak_month, g.lag_months, g.ok) for g in found] == [
        ("kuttanad", 6, 7, 1, True),
        ("salt-lake", 7, 8, 1, True),
    ]


def test_lag_wraps_over_the_year_end_and_flags_long_lags():
    pulse, climate = fixture_rows()
    shifted = [c.model_copy(update={"wettest_month": 11}) for c in climate]
    found = pulse_physics.lags(pulse, shifted)
    assert [(g.lag_months, g.ok) for g in found] == [(8, False), (9, False)]
    assert "| kuttanad | 11 | 7 | 8 | inspect |" in pulse_physics.report(found)


def test_month_of_maps_days_of_a_365_day_year():
    assert [pulse_physics.month_of(d) for d in (1, 31, 32, 59, 60, 365)] == [1, 1, 2, 2, 3, 12]


def test_command_writes_the_report_and_skips_without_marts(tmp_path):
    runner = CliRunner()
    out = tmp_path / "report.md"
    result = runner.invoke(data_cli.app, ["pulse-physics", "--root", str(tmp_path), "--out", str(out)])
    assert "skipped" in result.output and not out.exists()
    (tmp_path / "marts").mkdir()
    for name in ("mart_entry_pulse", "mart_entry_climate"):
        (tmp_path / "marts" / f"{name}.json").write_text((MARTS / f"{name}.json").read_text())
    result = runner.invoke(data_cli.app, ["pulse-physics", "--root", str(tmp_path), "--out", str(out)])
    assert result.exit_code == 0 and "kuttanad: lag 1 months (ok)" in result.output
    assert "| salt-lake | 7 | 8 | 1 | ok |" in out.read_text()
