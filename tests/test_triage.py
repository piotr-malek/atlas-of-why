import json

import pytest
from fastapi.testclient import TestClient

from atlas import triage

CARDS = [
    ("a1", "Q1", "kerala_backwaters", 0.9, [1.0, 0.0, 0.0]),
    ("a2", "Q1", "kerala_backwaters", 0.8, [0.0, 1.0, 0.0]),
    ("a3", "Q1", "kerala_backwaters", 0.7, [0.99, 0.1, 0.0]),
    ("b1", "Q2", "sri_lanka_tanks", 0.6, [0.0, 0.0, 1.0]),
]


@pytest.fixture
def client(con):
    for qid, country, place in [("Q1", "IN", "Kuttanad"), ("Q2", "LK", "Tissa Wewa")]:
        con.execute(
            "INSERT INTO hotspots (qid, country, label, enwiki_title, lat, lon) VALUES (?, ?, ?, ?, 9, 80)",
            [qid, country, place, place],
        )
        con.execute(
            "INSERT INTO hotspot_season (qid, season_id, season_score, shortlisted, enrichment) VALUES (?, 's01', 0.5, "
            "TRUE, ?)",
            [qid, json.dumps({"en_lead": f"{place} lead.", "image": None})],
        )
    for card_id, qid, system, score, vector in CARDS:
        con.execute(
            "INSERT INTO questions (id, qid, season_id, system_id, text, hook, forces, embedded_assumptions, "
            "positivity, est_depth, novelty, score, score_components, embedding) "
            "VALUES (?, ?, 's01', ?, ?, 'hook', ['monsoon'], '[]', 4, 4, 1.0, ?, '{}', ?)",
            [card_id, qid, system, f"Question {card_id}?", score, vector],
        )
    con.close()
    return TestClient(triage.create_app("s01"))


def decide(client, card_id, decision="keep", note=""):
    return client.post(
        "/decide", data={"question_id": card_id, "decision": decision, "note": note}, headers={"HX-Request": "true"}
    )


def test_card_view_shows_the_best_card_and_the_queue(client):
    page = client.get("/").text
    assert "<html" in page and "Question a1?" in page and "untriaged 4" in page and "Kuttanad lead." in page


def test_a_decision_returns_the_next_card_as_a_fragment(client):
    response = decide(client, "a1", note="good one")
    assert "<html" not in response.text and "kept 1" in response.text and "Question a2?" in response.text
    full = client.post("/decide", data={"question_id": "a2", "decision": "skip"})
    assert "<html" in full.text and "skipped 1" in full.text


def test_keeping_a_card_reranks_its_near_duplicates(client):
    decide(client, "a1")
    rows = {r.id: r for r in triage.table(_con(), "s01")}
    assert rows["a3"].novelty == pytest.approx(1 - 0.995, abs=0.01) and rows["a3"].score < 0.7
    assert rows["a2"].novelty == pytest.approx(1.0)


def test_no_more_than_two_cards_in_a_row_from_one_system(client):
    decide(client, "a1")
    response = decide(client, "a2", "skip")
    assert "Question b1?" in response.text
    response = decide(client, "b1", "later")
    assert "Question a3?" in response.text


def test_undo_puts_the_last_card_back(client):
    decide(client, "a1")
    response = client.post("/undo", headers={"HX-Request": "true"})
    assert "undid a1" in response.text and "Question a1?" in response.text and "untriaged 4" in response.text


def test_table_filters_and_bulk_actions(client):
    page = client.get("/table", params={"country": "LK"}).text
    assert "Question b1?" in page and "Question a1?" not in page
    response = client.post(
        "/bulk", data={"ids": ["a1", "a2"], "decision": "skip", "back": "/table?decision=skip"}, follow_redirects=False
    )
    assert response.status_code == 303 and response.headers["location"] == "/table?decision=skip"
    page = client.get("/table", params={"decision": "skip"}).text
    assert "Question a1?" in page and "Question a2?" in page and "Question b1?" not in page
    page = client.get("/table", params={"min_score": "0.75", "decision": "untriaged"}).text
    assert "Question a" not in page


def _con():
    from atlas import db

    return db.connect()
