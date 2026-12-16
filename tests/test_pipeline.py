import json
from datetime import UTC, date, datetime

import httpx
import pytest

from atlas import consolidate, dig, dossier, draft, entries, extract, lint, llm, verify

PASSAGE = (
    "Kuttanad lies 1.2 to 3.0 metres below sea level. Farmers built bunds of mud and coconut trunks to keep "
    "the water out. The Thanneermukkom bund was finished in 1975 to stop salt water entering the fields."
)
SECOND = "Rice in Kuttanad is grown 1.2 to 3.0 metres below sea level, says the state agriculture department report."

EXTRACTION = {
    "claims": [
        {
            "claim": "Kuttanad lies 1.2 to 3.0 m below sea level.",
            "quote": "Kuttanad lies 1.2 to 3.0 metres below sea level",
            "quote_en": None,
            "relevance": 3,
        },
        {
            "claim": "Farmers built mud bunds.",
            "quote": "Farmers built bunds of mud and coconut trunks",
            "quote_en": None,
            "relevance": 3,
        },
        {
            "claim": "The bund was finished in 1975.",
            "quote": "The Thanneermukkom bund was finished in 1975",
            "quote_en": None,
            "relevance": 2,
        },
        {
            "claim": "Invented.",
            "quote": "Kuttanad has the tallest stilt houses in Asia",
            "quote_en": None,
            "relevance": 3,
        },
        {
            "claim": "Loosely related.",
            "quote": "to stop salt water entering the fields",
            "quote_en": None,
            "relevance": 1,
        },
    ]
}
EXTRACTION_2 = {
    "claims": [
        {
            "claim": "Kuttanad rice grows 1.2 to 3.0 m below sea level.",
            "quote": "Rice in Kuttanad is grown 1.2 to 3.0 metres below sea level",
            "quote_en": None,
            "relevance": 3,
        }
    ]
}
DOSSIER = {
    "answer": "Kuttanad is below sea level, so farmers built bunds.",
    "answer_groups": ["g1", "g2", "g99"],
    "points": [
        {"heading": "Below the sea", "text": "The land is below sea level.", "groups": ["g1"]},
        {"heading": "Bunds", "text": "Farmers built bunds.", "groups": ["g2"]},
        {"heading": "Salt", "text": "A bund stops salt water.", "groups": ["g3"]},
    ],
    "angles": [{"title": "Farming below the sea", "pitch": "How a delta became fields."}],
    "assumption_checks": [],
    "gaps": ["How much it rains"],
    "follow_ups": [{"question": "Where does the salt water come from?", "kind": "upstream"}],
}
WORDS = "word " * 40
DRAFT = {
    "title": "Why do farmers in Kuttanad grow rice below sea level?",
    "dek": "A delta where the fields sit lower than the sea.",
    "opening": "You stand on a mud bank. The canal water is higher than the rice beside you. " + WORDS.strip() + ".",
    "land_and_water": "Kuttanad lies 1.2 to 3.0 metres below sea level [c:g1]. " + "The ground is low. " * 2,
    "people": (
        "Farmers built bunds of mud and coconut trunks [c:g2]. A bund finished in 1975 keeps out the salt [c:g3]."
    ),
    "change": "The rains peak in June [c:d.kuttanad.climate_wettest_month].",
    "notice": ["The water is higher than the fields.", "Look for coconut-trunk bunds.", "Watch the pumps."],
}


def verdict_for(sentence: str) -> dict:
    if "[c:" in sentence:
        return {"verdict": "supported", "problem": None, "fix": None}
    if sentence.startswith("The ground is low"):
        return {"verdict": "unsupported", "problem": "no source", "fix": None}
    return {"verdict": "no_claim", "problem": None, "fix": None}


def embedding(text: str) -> list[float]:
    if "below sea level" in text:
        return [1.0, 0.0, 0.0]
    return [0.0, 0.0, 1.0] if "1975" in text else [0.0, 1.0, 0.0]


def fake_model() -> llm.Ollama:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if request.url.path == "/api/embed":
            return httpx.Response(
                200,
                json={"embeddings": [embedding(t) for t in body["input"]]},
            )
        system, user = body["messages"][0]["content"], body["messages"][-1]["content"]
        if "extract facts" in system:
            content = EXTRACTION_2 if "agriculture department" in user else EXTRACTION
        elif "group near-duplicate" in system:
            n = user.count("\n") + 1 if "1." in user else 1
            members = [int(line.split(".")[0]) for line in user.splitlines() if line[:1].isdigit()]
            content = {
                "groups": [
                    {
                        "members": members,
                        "summary": "Kuttanad lies 1.2 to 3.0 m below sea level.",
                        "conflicting": False,
                        "conflict_note": None,
                    }
                ]
            }
            assert n
        elif "research dossier" in system:
            content = DOSSIER
        elif "write entries" in system:
            content = DRAFT
        else:
            sentence = user.split("Sentence:\n", 1)[1].split("\n", 1)[0]
            content = verdict_for(sentence)
        return httpx.Response(200, json={"message": {"content": json.dumps(content)}})

    return llm.Ollama(transport=httpx.MockTransport(handler))


@pytest.fixture
def question(con):
    con.execute(
        "INSERT INTO hotspots (qid, country, label, enwiki_title, lat, lon) "
        "VALUES ('Q1', 'IN', 'Kuttanad', 'Kuttanad', 9.4, 76.4)"
    )
    con.execute(
        "INSERT INTO questions (id, qid, season_id, system_id, text, forces) VALUES "
        "('q1', 'Q1', 's01', 'kerala_backwaters', "
        "'Why do farmers in Kuttanad grow rice below sea level?', ['reclamation'])"
    )
    con.execute("INSERT INTO subquestions VALUES ('q1:s0', 'q1', 'sub', 0, 'How low is the land?')")
    for sid, family, url, text in [
        ("s1", "wikipedia", "https://en.wikipedia.org/wiki/Kuttanad", PASSAGE),
        ("s2", "official", "https://agri.kerala.gov.in/report", SECOND),
    ]:
        con.execute(
            "INSERT INTO sources (id, question_id, url, title, lang, family, fetched_at) "
            "VALUES (?, 'q1', ?, ?, 'en', ?, ?)",
            [sid, url, f"Title {sid}", family, datetime(2026, 12, 13)],
        )
        con.execute("INSERT INTO chunks VALUES (?, ?, 0, NULL, ?, 50, 0.9, NULL)", [f"{sid}#0", sid, text])
    con.execute(
        "INSERT INTO data_facts VALUES ('kuttanad:climate_wettest_month', 'kuttanad', "
        "'June is the wettest month.', 'climate_year', DATE '2026-12-12')"
    )
    return dig.load(con, "q1")


def test_the_pipeline_from_chunks_to_a_published_entry(con, question, tmp_path):
    client = fake_model()
    kept, rejected = extract.extract(con, question, client=client)
    assert (kept, rejected) == (4, 2)
    reasons = {r[0] for r in con.execute("SELECT reason FROM claim_rejections").fetchall()}
    assert reasons == {"not found in the source", "relevance 1"}
    spans = {r[0] for r in con.execute("SELECT source_span FROM claims").fetchall()}
    assert "Kuttanad lies 1.2 to 3.0 metres below sea level" in spans

    counts = consolidate.consolidate(con, question, client=client)
    assert counts["claims"] == 4 and counts["groups"] == 3
    g1 = con.execute("SELECT status, families FROM claim_groups WHERE id = 'q1:g1'").fetchone()
    assert g1 == ("solid", ["official", "wikipedia"])

    path = dossier.write_dossier(con, question, client=client)
    saved = json.loads(path.with_suffix(".json").read_text())
    assert saved["point_id"] == "kuttanad"
    assert saved["dropped_refs"] == ["g99"]
    assert "d:kuttanad:climate_wettest_month" in path.read_text()

    entry_path = draft.write_draft(con, question, client=client)
    assert entry_path.name == "kuttanad.md"
    assert entries.get(con, "kuttanad").status == "draft"
    known = {"g1", "g2", "g3", "d.kuttanad.climate_wettest_month"}
    problems = lint.lint(entry_path.read_text(), ["Kuttanad"], known)
    assert not [p for p in problems if p.level == "error"]
    assert any("no citation" in p.message and "ground is low" in p.message for p in problems)

    verify.verify(con, "kuttanad", client=client)
    assert entries.refresh(con, "kuttanad") == "draft"
    with pytest.raises(entries.StatusError):
        entries.approve(con, "kuttanad", read_sensitivity=False, now=datetime.now(UTC).replace(tzinfo=None))

    report = json.loads(next((tmp_path / "workbench" / "verify").glob("*.json")).read_text())
    bad = next(r["key"] for r in report if r["verdict"] == "unsupported")
    (tmp_path / "workbench" / "overrides").mkdir(parents=True, exist_ok=True)
    (tmp_path / "workbench" / "overrides" / "kuttanad.yaml").write_text(
        f"{bad}: scene-setting, fine without a source\n"
    )
    assert entries.refresh(con, "kuttanad") == "verified"

    con.execute("INSERT INTO advice VALUES ('IN', now(), ['none'], 'no warnings', 'https://gov.uk')")
    entries.approve(con, "kuttanad", read_sensitivity=False, now=datetime.now(UTC).replace(tzinfo=None))
    assert entries.get(con, "kuttanad").status == "approved"

    out = tmp_path / "out"
    site, claims = entries.publish(con, "kuttanad", out=out, wayback=False, push=False, today=date(2026, 12, 16))
    text = site.read_text()
    assert "[c:" not in text and "[^1]" in text and "[^4]:" in text
    assert "ERA5" in text
    claims_file = json.loads(claims.read_text())
    assert claims_file["citations"][0]["claims"][0]["quote"]
    assert entries.get(con, "kuttanad").status == "approved"

    entry_path.write_text(entry_path.read_text().replace("You stand", "You are standing"))
    assert entries.refresh(con, "kuttanad") == "edited"
    with pytest.raises(entries.StatusError):
        entries.publish(con, "kuttanad", out=out, wayback=False, push=False)


def test_lint_catches_the_template_rules():
    text = (
        "---\ntitle: A stunning place nobody names\nnotice: [one]\n---\n\n## Opening\n\nShort.\n\n## People\n\n"
        "They came [c:g7]. [[NEED: a date]]\n"
    )
    problems = {(p.where, p.message.split(" (")[0]) for p in lint.lint(text, ["Kuttanad"], {"g1"})}
    assert ("title", "does not name the place") in problems
    assert ("style", "banned phrase “stunning”") in problems
    assert ("citations", "unknown claim id g7") in problems
    assert ("notice", "1 bullets") in problems
    assert any(where == "need" for where, _ in problems)
    assert any(where == "sections" for where, _ in problems)


def test_extract_skips_a_chunk_whose_answer_stays_invalid(con, question):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["options"]["num_predict"] > 0
        if "agriculture department" in body["messages"][-1]["content"]:
            return httpx.Response(200, json={"message": {"content": '{"claims": [{"claim": "cut off'}})
        return httpx.Response(200, json={"message": {"content": json.dumps(EXTRACTION)}})

    kept, rejected = extract.extract(con, question, client=llm.Ollama(transport=httpx.MockTransport(handler)))
    reasons = [r[0] for r in con.execute("SELECT reason FROM claim_rejections").fetchall()]
    assert "model error: ValidationError" in reasons
    assert kept > 0
