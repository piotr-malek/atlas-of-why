import json
import re

from atlas import gaps, read, research, review, verify
from atlas.http import Http
from tests.test_story import claim, claude, load_question

NOTE_ONLY = "When the rains come, [more water pours in than leaves](note:lake-balance), so the level climbs."
PARTLY = "The weir holds the lake two metres high. [c:r002]"
OPENING = " ".join(f"Field {i} lies low and wet all the year round. [c:r001]" for i in range(20))


def at(url: str, text: str, answers: list[str]) -> dict:
    return claim(text, answers) | {"url": url}


def setup(con, data_dir):
    load_question(con)
    research.load(
        con,
        "q1",
        [
            at("https://en.wikivoyage.org/wiki/K", "Boats leave the jetty.", ["v1"]),
            at("https://www.airial.travel/k", "There is no ticket.", ["v5"]),
        ],
        [],
        "v",
    )
    path = data_dir / "workbench" / "drafts" / "k.md"
    path.parent.mkdir(parents=True)
    path.write_text(
        "---\ntitle: Why is Kuttanad low?\ndek: Low.\nvisit:\n  see: Boats leave the jetty. [c:v001]\n"
        "  good_to_know: There is no ticket. [c:v002]\n---\n\n"
        f"## Opening\n\n{OPENING}\n\n## Land and water\n\n{NOTE_ONLY} {PARTLY}\n\n"
        "Farmers pump the fields dry. [c:r002] Again, field 3 lies low and wet. [c:r001]\n\n"
        "## Questions readers ask\n\n**Is it low?** Yes, field 4 lies low and wet. [c:r001]\n"
    )
    con.execute("INSERT INTO entries (slug, question_id, status, path) VALUES ('k', 'q1', 'draft', ?)", [str(path)])

    def verdicts(prompt: str) -> dict:
        keys = re.findall(r"^- ([0-9a-f]{12}) \[", prompt, re.M)
        partly = verify.sentence_key(PARTLY)
        return {
            "sentences": [
                {"key": k, "verdict": "partly", "problem": "two metres not backed"}
                if k == partly
                else {"key": k, "verdict": "supported"}
                for k in keys
            ]
        }

    client, _ = claude(verdicts)
    verify.verify(con, "k", client=client)
    folder = data_dir / "workbench" / "reviews"
    folder.mkdir(parents=True)
    item = {"passed": True, "failures": []}
    told = review.Review(
        checklist={f"K{i}": item for i in range(1, 10)},
        reader_questions=[],
        repeats=[
            {"first": "Again, field 3 lies low", "second": "Field 3 lies low and wet all the year round."},
            {"first": "Field 4 lies low and wet all the year round.", "second": "Yes, field 4 lies low"},
        ],
    )
    (folder / "k-0.json").write_text(told.model_dump_json())
    return path


def test_find_lists_every_kind_of_gap(con, data_dir):
    setup(con, data_dir)
    found = {g.id: g for g in gaps.find(con, "k")}
    assert found[verify.sentence_key(PARTLY)].kind == "evidence"
    assert found[verify.sentence_key(NOTE_ONLY)].problem.startswith("rests only on the general rule")
    assert found[verify.sentence_key("There is no ticket. [c:v002]")].kind == "source"
    assert found["visit:see"].problem.startswith("1 sites behind it")
    assert found["visit:getting_there"].problem.endswith("the line is missing")
    assert found["length:Opening"].problem.startswith("200 words") and len(found["length:Opening"].keys) == 20
    repeat = found[f"repeat:{verify.sentence_key('Again, field 3 lies low and wet. [c:r001]')}"]
    assert repeat.keys == [verify.sentence_key("Again, field 3 lies low and wet. [c:r001]")]
    assert repeat.problem.startswith("tells again what “Field 3 lies low")
    assert {g.kind for g in found.values() if g.ask is None} == {"length", "repeat"}
    assert sum(g.kind == "repeat" for g in found.values()) == 1


def test_research_reads_new_pages_and_numbers_gap_claims_on(con, data_dir, monkeypatch):
    setup(con, data_dir)
    found = gaps.find(con, "k")
    read_pages = []

    def fake_read(con, question, plan, pages, **kwargs):
        read_pages.append([p.url for p in pages])
        return [at(pages[-1].url, "The weir keeps the dry-season level.", [found[0].id])], []

    monkeypatch.setattr(read, "read", fake_read)
    leads = {"leads": [{"url": "https://airial.travel/x", "title": "x", "why": "", "answers": []}]}
    leads["leads"].append({"url": "https://example.org/survey", "title": "Survey", "why": "", "answers": []})
    client, calls = claude(lambda _: leads)
    http = Http(cache_dir=data_dir / "cache")
    assert gaps.research_gaps(con, "k", found, http=http, client=client) == ["g001"]
    assert read_pages == [["https://example.org/survey"]]
    assert "en.wikivoyage.org" not in calls[0] and "visit:see:" in calls[0]
    assert found[0].found == 1
    refs = gaps.research_gaps(con, "k", found, http=http, urls=["https://example.org/extra"], client=client)
    assert refs == ["g002"] and read_pages[-1] == ["https://example.org/extra"]
    ids = [r[0] for r in con.execute("SELECT id FROM claim_groups WHERE id LIKE 'q1:g%' ORDER BY id").fetchall()]
    assert ids == ["q1:g001", "q1:g002"]
    research.load(con, "q1", [claim("Fields lie low.", [])], [])
    gaps.reload(con, "q1")
    assert con.execute("SELECT count(*) FROM claim_groups WHERE id LIKE 'q1:g%'").fetchone()[0] == 2


def test_revise_rewrites_only_listed_sentences_and_hides_blocked_claims(con, data_dir):
    path = setup(con, data_dir)
    found = [g for g in gaps.find(con, "k") if g.kind in ("evidence", "source")]
    note_key = verify.sentence_key(NOTE_ONLY)
    fixes = {
        "fixes": [
            {"key": note_key, "action": "rewrite", "text": "The lake rises about a metre in the rains. [r003]"},
            {"key": verify.sentence_key("There is no ticket. [c:v002]"), "action": "delete"},
            {"key": "not-listed", "action": "delete"},
        ]
    }
    client, calls = claude(lambda _: fixes)
    assert gaps.revise(con, "k", found, [], client=client) == 2
    text = path.read_text()
    assert "The lake rises about a metre in the rains. [c:r003]" in text and NOTE_ONLY not in text
    assert "good_to_know" not in text and "v001 Boats leave the jetty." in calls[0]
    assert "v002" not in calls[0].split("All claim ids you may cite")[1]


def test_report_lists_what_is_left_for_the_editor(con, data_dir):
    setup(con, data_dir)
    found = gaps.find(con, "k")
    path = gaps.report("k", "text", found, found[:1], 0, [])
    assert "Still open: 1." in path.read_text()
    assert json.loads(path.with_suffix(".json").read_text())["left"][0]["kind"] == "evidence"
