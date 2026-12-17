import json
from datetime import datetime

import httpx
import pytest

from atlas import evals, llm, runs


def test_best_matches_takes_the_closest_found_claim_per_gold_claim():
    scores = evals.best_matches([[1, 0], [0, 1]], [[1, 0], [1, 1]])
    assert scores == pytest.approx([1.0, 2**-0.5])
    assert list(evals.best_matches([[1, 0]], [])) == [0.0]


def test_claim_recall_counts_gold_claims_found_cited_given_and_extracted(con, tmp_path, monkeypatch):
    vectors = {"rice": [1.0, 0.0, 0.0], "bund": [0.0, 1.0, 0.0], "salt": [0.0, 0.0, 1.0], "eel": [1.0, 1.0, 1.0]}
    gold = {"claims": [{"id": f"k{n}", "claim": word} for n, word in enumerate(vectors)]}
    dossier = {
        "groups": {"g1": {}, "g2": {}},
        "answer_groups": ["g1"],
        "points": [{"groups": []}],
        "assumption_checks": [],
    }
    (tmp_path / "dossier.json").write_text(json.dumps(dossier))
    monkeypatch.setattr(evals, "gold", lambda slug: gold)
    monkeypatch.setattr(evals, "_dossier_json", lambda con, qid: tmp_path / "dossier.json")
    for n, (word, group) in enumerate([("rice", "g1"), ("bund", "g2"), ("salt", "g3")]):
        con.execute(
            "INSERT INTO claims (id, question_id, chunk_id, text, quote, source_span, group_id, embedding) "
            "VALUES (?, 'q1', 'c', ?, '', '', ?, ?)",
            [f"c{n}", word, f"q1:{group}", vectors[word]],
        )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"embeddings": [vectors[t] for t in json.loads(request.content)["input"]]})

    client = llm.Ollama(transport=httpx.MockTransport(handler))
    result = evals.claim_recall(con, "kuttanad", "q1", client=client)
    assert (result["recall_cited"], result["recall_dossier"], result["recall_extracted"]) == (0.25, 0.5, 0.75)
    assert result["missed"] == ["k2", "k3"]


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
