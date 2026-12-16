from atlas import config, db


def test_init_is_idempotent(data_dir):
    first = db.init()
    second = db.init()
    assert first[0] == "001_initial" and len(first) == len(db.migrations())
    assert second == []
    with db.connect() as con:
        counts = db.table_counts(con)
    assert counts["countries"] == len(config.scope().countries)
    assert counts["forces"] == len(config.forces())
    assert counts["seasons"] == len(config.season_ids())


def test_plan_tables_exist(con):
    tables = set(db.table_counts(con))
    expected = {
        "countries", "forces", "seasons", "hotspots", "hotspot_season", "questions", "triage", "subquestions",
        "sources", "chunks", "claims", "claim_groups", "dossiers", "links", "entries", "verify_reports", "runs",
        "points", "data_facts", "advice", "advice_decisions", "entry_events",
    }  # fmt: skip
    assert expected <= tables


def test_triage_rejects_unknown_decision(con):
    con.execute("INSERT INTO triage (question_id, decision) VALUES ('q1', 'keep')")
    try:
        con.execute("INSERT INTO triage (question_id, decision) VALUES ('q2', 'maybe')")
    except Exception as e:
        assert "CHECK" in str(e) or "Constraint" in str(e)
    else:
        raise AssertionError("expected a CHECK constraint error")
