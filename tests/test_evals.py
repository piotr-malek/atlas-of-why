from datetime import datetime

import pytest

from atlas import evals, runs


def test_best_matches_takes_the_closest_found_claim_per_gold_claim():
    scores = evals.best_matches([[1, 0], [0, 1]], [[1, 0], [1, 1]])
    assert scores == pytest.approx([1.0, 2**-0.5])
    assert list(evals.best_matches([[1, 0]], [])) == [0.0]


def test_gold_evidence_shows_claims_with_their_quotes():
    text = evals.gold_evidence("kuttanad", ["k06", "zz"])
    assert text.startswith("[k06] Four of Kerala's major rivers")
    assert "source quote" in text
    assert "[zz] (not found)" in text


def test_runtime_sums_the_dig_steps_of_one_question(con):
    for step, entity, seconds in [
        ("expand", "q1", 60.0),
        ("extract", "q1:abc#0", 600.0),
        ("extract", "q2:abc#0", 999.0),
        ("verify", "q1:x", 999.0),
    ]:
        runs.record(
            con,
            step=step,
            entity=entity,
            key="k",
            prompt_version=None,
            model=None,
            status="ok",
            started_at=datetime(2026, 12, 16),
            duration_s=seconds,
        )
    result = evals.runtime(con, "q1")
    assert result["seconds_by_step"] == {"expand": 60, "extract": 600}
    assert result["minutes"] == 11.0
