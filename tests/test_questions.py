import json

import httpx
import numpy as np
import pytest

from atlas import llm, questions, season

CARDS = {
    "cards": [
        {
            "text": "Why do the fields of Kuttanad lie below the sea?",
            "hook": "Farmers grow rice up to 3 m below sea level.",
            "forces": ["salinity", "not_a_force"],
            "embedded_assumptions": ["the fields lie below sea level"],
            "positivity": 5,
            "est_depth": 4,
        },
        {
            "text": "Why are the fields of Kuttanad below the sea?",
            "hook": "Same question in other words.",
            "forces": ["salinity"],
            "embedded_assumptions": [],
            "positivity": 4,
            "est_depth": 4,
        },
        {
            "text": "How do Kuttanad boats carry rice?",
            "hook": "Houseboats were rice barges.",
            "forces": ["monsoon"],
            "embedded_assumptions": [],
            "positivity": 4,
            "est_depth": 2,
        },
    ]
}


def vector(text: str) -> list[float]:
    return [0.6, 0.8, 0.0] if "boats" in text else [1.0, 0.05 if "lie" in text else 0.0, 0.0]


def fake_model(prompts: list[str]) -> llm.Ollama:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if request.url.path == "/api/embed":
            return httpx.Response(200, json={"embeddings": [vector(t) for t in body["input"]]})
        prompts.append(body["messages"][-1]["content"])
        return httpx.Response(200, json={"message": {"content": json.dumps(CARDS)}})

    return llm.Ollama(transport=httpx.MockTransport(handler))


def add_hotspot(con, qid="Q1435109", score=0.8):
    con.execute(
        "INSERT INTO hotspots (qid, country, label, enwiki_title, lat, lon, kind) VALUES (?, 'IN', 'Kuttanad', "
        "'Kuttanad', 9.4, 76.4, 'landform')",
        [qid],
    )
    enrichment = {"en_lead": "Kuttanad is a region below sea level where rice is farmed.", "wikivoyage": None}
    con.execute(
        "INSERT INTO hotspot_season (qid, season_id, system_id, season_score, shortlisted, enrichment) "
        "VALUES (?, 's01', 'kerala_backwaters', ?, TRUE, ?)",
        [qid, score, json.dumps(enrichment)],
    )


def test_cards_are_written_scored_and_deduplicated(con):
    add_hotspot(con)
    prompts: list[str] = []
    made, dropped = questions.generate(con, "s01", client=fake_model(prompts))
    assert (made, dropped) == (2, 1)
    assert "Kuttanad is a region below sea level" in prompts[0] and "Kerala backwaters" in prompts[0]
    rows = con.execute("SELECT text, forces, score, score_components FROM questions ORDER BY score DESC").fetchall()
    assert rows[0][0].startswith("Why do the fields") and rows[0][1] == ["salinity"]
    assert rows[0][2] == round(0.4 * 0.8 + 0.2 * 5 / 5 + 0.2 * 4 / 5 + 0.2 * 1.0, 4)
    assert json.loads(rows[0][3])["novelty"] == 1.0


def test_a_rerun_drops_every_card_it_already_has(con):
    add_hotspot(con)
    questions.generate(con, "s01", client=fake_model([]))
    assert questions.generate(con, "s01", client=fake_model([])) == (0, 3)


def test_prune_drops_untriaged_cards_of_dropped_hotspots_and_old_prompts_but_keeps_triaged_ones(con):
    add_hotspot(con)
    questions.generate(con, "s01", client=fake_model([]))
    boats = con.execute("SELECT id FROM questions WHERE text LIKE '%boats%'").fetchone()[0]
    con.execute("INSERT INTO triage (question_id, decision) VALUES (?, 'keep')", [boats])
    con.execute("UPDATE hotspot_season SET shortlisted = FALSE")
    assert questions.prune(con, "s01", client=fake_model([])) == 1
    con.execute("UPDATE hotspot_season SET shortlisted = TRUE")
    assert questions.generate(con, "s01", client=fake_model([]))[0] == 1
    con.execute("UPDATE runs SET prompt_version = 'questions-0' WHERE step = 'questions'")
    assert questions.prune(con, "s01", client=fake_model([])) == 1
    assert [r[0] for r in con.execute("SELECT id FROM questions").fetchall()] == [boats]


def test_rerank_lowers_cards_close_to_a_kept_question(con):
    add_hotspot(con)
    questions.generate(con, "s01", client=fake_model([]))
    boats = con.execute("SELECT id, score FROM questions WHERE text LIKE '%boats%'").fetchone()
    fields = con.execute("SELECT id, score FROM questions WHERE text LIKE '%fields%'").fetchone()
    con.execute("INSERT INTO triage (question_id, decision) VALUES (?, 'keep')", [boats[0]])
    assert questions.rerank(con, "s01") == 1
    novelty, score = con.execute("SELECT novelty, score FROM questions WHERE id = ?", [fields[0]]).fetchone()
    assert novelty == pytest.approx(0.4, abs=0.05) and score < fields[1]


def test_novelty_is_one_minus_the_closest_kept_cosine():
    kept = np.array([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32)
    assert questions.novelty(np.array([0.6, 0.8], dtype=np.float32), kept) == pytest.approx(0.2)
    assert questions.novelty(np.array([1.0, 0.0]), np.zeros((0, 2))) == 1.0


def test_percent_ranks_put_unknowns_last():
    assert season.percent_ranks([3, None, 1, 2]) == [1.0, 0.0, 0.0, 0.5]
    assert season.percent_ranks([None, 4]) == [0.5, 0.5]


def test_candidates_keep_matched_places_and_their_neighbours(con):
    con.execute(
        """
        CREATE TABLE mart_hotspots AS SELECT * FROM (VALUES
            ('Q1', 'IN', 'Kuttanad', 'Kuttanad', 9.40, 76.40, 'landform', 0.9, 'indian_ocean',
             ['s01/kerala_backwaters'], NULL, TRUE, 1, 1, 'Laccadive Sea', 0, 1.0, 0.9, 0.9, 0.5, FALSE, 30, 900),
            ('Q2', 'IN', 'Near', 'Near', 9.90, 76.70, 'settlement', 0.5, 'indian_ocean',
             [], NULL, FALSE, 2, 2, 'Laccadive Sea', 0, 1.0, 0.5, 0.5, 0.5, FALSE, 10, 100),
            ('Q3', 'IN', 'Far', 'Far', 28.6, 77.2, 'settlement', 0.9, 'indian_ocean',
             [], NULL, FALSE, 3, 3, 'Bay of Bengal', 0, 1.0, 0.9, 0.9, 0.5, FALSE, 50, 5000),
            ('Q4', 'IN', 'Airport', 'Airport', 9.41, 76.41, 'airport', 0.9, 'indian_ocean',
             ['s01/kerala_backwaters'], NULL, FALSE, 1, 1, 'Laccadive Sea', 0, 1.0, 0.9, 0.9, 0.5, FALSE, 5, 50)
        ) AS t(qid, country, label, enwiki_title, lat, lon, kind, base_score, half, systems, gap_wiki,
               has_wikivoyage, basin_id, main_basin_id, outlet_sea, endo, lang_gap, pageviews_pct, sitelinks_pct,
               lang_gap_pct, is_whs, sitelinks, en_views_60d)
        """
    )
    from atlas import config

    rows = {r["qid"]: r for r in season.candidates(con, config.season("s01"))}
    assert set(rows) == {"Q1", "Q2"}
    assert rows["Q1"]["season_fit"] == 1.0 and rows["Q2"]["season_fit"] == 0.5
    assert rows["Q2"]["system_id"] == "kerala_backwaters" and rows["Q2"]["local_titles"] is None


def test_an_included_place_joins_the_shortlist_without_rebuilding_it(con, monkeypatch):
    from atlas import config

    test_candidates_keep_matched_places_and_their_neighbours(con)
    con.execute(
        "CREATE OR REPLACE TABLE mart_hotspots AS "
        "SELECT * REPLACE (base_score::DOUBLE AS base_score) FROM mart_hotspots"
    )
    add_hotspot(con, qid="Q9")
    real = config.season("s01")
    monkeypatch.setattr(config, "season", lambda _: real.model_copy(update={"include": ["Q2"]}))
    monkeypatch.setattr(season, "wiki_lead", lambda http, site, title: (f"{title} lies by the backwaters.", None))
    monkeypatch.setattr(season, "osm_feature_types", lambda *a: 3)
    monkeypatch.setattr(season, "research_depth", lambda *a: 1.0)
    monkeypatch.setattr(season.embed, "embed", lambda con, texts, **kw: [[1.0, 0.0]] * len(texts))
    assert season.build(con, "s01", None, included_only=True) == 1
    rows = con.execute("SELECT qid, shortlisted FROM hotspot_season ORDER BY qid").fetchall()
    assert rows == [("Q2", True), ("Q9", True)]
