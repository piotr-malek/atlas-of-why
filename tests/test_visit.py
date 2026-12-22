import json
import re

import yaml

from atlas import entries, lint, repair, research, verify, visit
from tests.test_story import claim, claude, load_question

BLOCK = {
    "place": {"name": "Kuttanad", "region": "Kerala", "country": "India"},
    "see": "Farmers walk the dykes above their fields. [c:v001]",
    "getting_there": "Boats leave Alappuzha for the fields. [c:v002]",
    "best_time": "Go after the rains. [c:v002]",
    "good_to_know": None,
}


def entry(con, data_dir) -> object:
    load_question(con)
    research.load(
        con, "q1", [claim("Farmers walk the dykes.", ["v1"]), claim("Boats leave Alappuzha.", ["v3"])], [], "v"
    )
    path = data_dir / "workbench" / "drafts" / "k.md"
    path.parent.mkdir(parents=True)
    path.write_text(
        "---\ntitle: Why do farmers in Kuttanad grow rice below sea level?\ndek: Low.\npin:\n  lat: 9.4\n  lon: 76.4\n"
        "notice:\n- Pumps. [c:r002]\n---\n\n## Opening\n\nThe fields lie low. [c:r001]\n"
    )
    con.execute("INSERT INTO entries (slug, question_id, status, path) VALUES ('k', 'q1', 'draft', ?)", [str(path)])
    return path


def test_visit_claims_load_beside_the_story_claims(con):
    load_question(con)
    research.load(con, "q1", [claim("Boats leave Alappuzha.", ["v3"])], [], "v")
    research.load(con, "q1", [claim("Boats leave Alappuzha at dawn.", ["v3"])], [], "v")
    ids = [r[0] for r in con.execute("SELECT id FROM claim_groups ORDER BY id").fetchall()]
    assert ids == ["q1:r001", "q1:r002", "q1:r003", "q1:v001"]
    assert con.execute("SELECT summary FROM claim_groups WHERE id = 'q1:v001'").fetchone()[0].endswith("at dawn.")


def test_write_visit_puts_the_block_after_the_pin_and_keeps_the_body(con, data_dir):
    path = entry(con, data_dir)
    body = path.read_text().split("---\n", 2)[2]
    client, calls = claude(lambda _: BLOCK)
    visit.write_visit(con, "k", client=client)
    text = path.read_text()
    front, new_body = lint.split_entry(text)
    assert new_body == body
    assert list(front)[:6] == ["title", "dek", "pin", "place", "visit", "visit_run"]
    assert front["visit"] == {k: BLOCK[k] for k in ("see", "getting_there", "best_time")}
    assert "v001" in calls[0] and "The fields lie low." in calls[0] and "[c:r001]" not in calls[0]
    problems = [p for p in lint.lint(text, ["Kuttanad"], {"r001", "r002", "v001", "v002"}) if "isit" in p.where]
    assert [p.message.split(" (")[0] for p in problems] == ["7 words", "6 words", "4 words"]


def test_verify_checks_the_visit_sentences_and_repair_rewrites_them(con, data_dir):
    path = entry(con, data_dir)
    client, _ = claude(lambda _: BLOCK)
    visit.write_visit(con, "k", client=client)

    def verdicts(prompt: str) -> dict:
        keys = re.findall(r"^- ([0-9a-f]{12}) \[", prompt, re.M)
        return {"sentences": [{"key": k, "verdict": "supported"} for k in keys]}

    client, calls = claude(verdicts)
    results = json.loads(verify.verify(con, "k", client=client).with_suffix(".json").read_text())
    assert [r["section"] for r in results] == [
        "Opening",
        "Visit: What you'll see",
        "Visit: Getting there",
        "Visit: Best time",
    ]
    old = "Go after the rains. [c:v002]"
    new, done = repair.apply(
        path.read_text(), {"a": old}, [repair.Fix(key="a", action="rewrite", text="Go in the dry months. [c:v002]")]
    )
    assert done == 1
    assert yaml.safe_load(new.split("---\n")[1])["visit"]["best_time"] == "Go in the dry months. [c:v002]"
    assert new.split("---\n", 2)[2] == path.read_text().split("---\n", 2)[2]


def test_publish_turns_visit_markers_into_footnotes(con, data_dir):
    path = entry(con, data_dir)
    client, _ = claude(lambda _: BLOCK)
    visit.write_visit(con, "k", client=client)
    con.execute("UPDATE entries SET point_id = NULL WHERE slug = 'k'")
    text, _ = entries.build(con, "k", __import__("datetime").date(2026, 12, 20))
    front = yaml.safe_load(text.split("---\n")[1])
    assert front["place"]["region"] == "Kerala" and "visit_run" not in front
    assert re.fullmatch(r"Farmers walk the dykes above their fields\. \[\^\d+\]", front["visit"]["see"])
    assert path.exists()


def test_research_visit_searches_for_sights_when_fewer_than_four_sites_name_them(con, data_dir, monkeypatch):
    from atlas import read

    question = load_question(con)
    monkeypatch.setattr(visit, "pages", lambda *a, **k: [read.Page(url="https://en.wikivoyage.org/wiki/K")])
    sight = claim("Boats leave the jetty.", ["v1"]) | {"url": "https://en.wikivoyage.org/wiki/K"}
    monkeypatch.setattr(read, "read", lambda *a, **k: ([sight], []))
    asked = []

    def more(con, question, asks, before, **kwargs):
        asked.append((asks, before, kwargs["entity"]))
        return [claim("The market moves daily.", ["v1"])], [], ["https://example.org/market"]

    monkeypatch.setattr(read, "more", more)
    result = visit.research_visit(con, question, title="T", http=None)
    assert result == {"pages": 2, "claims": 2}
    assert list(asked[0][0]) == ["v1"] and asked[0][1] == {"https://en.wikivoyage.org/wiki/K"}
    assert asked[0][2] == "q1:visit"


def test_with_now_sets_the_three_levels_and_drops_old_ones():
    from atlas import visit

    text = "---\ntitle: T\nvisit:\n  see: Boats. [c:v001]\n  now_usual: Old. [c:v002]\n---\nBody.\n"
    out = visit.with_now(
        text, visit.Now(low="Salt water creeps in. [c:r010]", usual=None, high="Fields flood. [c:r011]")
    )
    front = __import__("yaml").safe_load(out.split("---\n")[1])
    assert front["visit"] == {
        "see": "Boats. [c:v001]",
        "now_low": "Salt water creeps in. [c:r010]",
        "now_high": "Fields flood. [c:r011]",
    }
    assert out.endswith("---\nBody.\n")
