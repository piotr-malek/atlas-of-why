import json
from datetime import datetime

import httpx
import pytest

from atlas import evals, llm, runs


def test_best_matches_takes_the_closest_found_claim_per_gold_claim():
    scores = evals.best_matches([[1, 0], [0, 1]], [[1, 0], [1, 1]])
    assert scores == pytest.approx([1.0, 2**-0.5])
    assert list(evals.best_matches([[1, 0]], [])) == [0.0]


def test_claim_recall_counts_gold_claims_found_and_cited(con, data_dir, monkeypatch):
    vectors = {"rice": [1.0, 0.0, 0.0], "bund": [0.0, 1.0, 0.0], "salt": [0.0, 0.0, 1.0], "eel": [1.0, 1.0, 1.0]}
    gold = {"claims": [{"id": f"k{n}", "claim": word} for n, word in enumerate(vectors)]}
    monkeypatch.setattr(evals, "gold", lambda slug: gold)
    for n, word in enumerate(["rice", "bund", "salt"], start=1):
        con.execute(
            "INSERT INTO claim_groups (id, question_id, summary, status, families, position) "
            "VALUES (?, 'q1', ?, 'single_source', ['press'], ?)",
            [f"q1:r{n:03d}", word, n],
        )
    path = data_dir / "workbench" / "drafts" / "x.md"
    path.parent.mkdir(parents=True)
    path.write_text("---\ntitle: x\n---\n\n## Opening\n\nRice grows. [c:r001]\n")
    con.execute(
        "INSERT INTO entries (slug, question_id, status, path) VALUES ('x', 'q1', 'draft', 'workbench/drafts/x.md')"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"embeddings": [vectors[t] for t in json.loads(request.content)["input"]]})

    client = llm.Ollama(transport=httpx.MockTransport(handler))
    result = evals.claim_recall(con, "kuttanad", "q1", client=client)
    assert (result["recall_found"], result["recall_cited"]) == (0.75, 0.25)
    assert result["missed"] == ["k3"]


def test_gold_evidence_shows_claims_with_their_quotes():
    text = evals.gold_evidence("kuttanad", ["k06", "zz"])
    assert text.startswith("[k06] Four of Kerala's major rivers")
    assert "source quote" in text
    assert "[zz] (not found)" in text


def test_runtime_sums_the_story_steps_of_one_question(con):
    for step, entity, seconds in [
        ("plan", "q1", 60.0),
        ("read", "q1:https://a.org#0", 600.0),
        ("read", "q2:https://a.org#0", 999.0),
        ("extract", "q1:x", 999.0),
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
    assert result["seconds_by_step"] == {"plan": 60, "read": 600}
    assert result["minutes"] == 11.0
