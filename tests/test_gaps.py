import json
import re
import subprocess

from atlas import gaps, llm, read, repair, research, review, verify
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


def claude_with_system(reply_for):
    calls = []

    def run(cmd, input, **kwargs):
        calls.append((cmd[cmd.index("--system-prompt") + 1], input))
        out = {"is_error": False, "structured_output": reply_for(input), "usage": {}, "total_cost_usd": 0.01}
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(out), stderr="")

    return llm.ClaudeCode(runner=run), calls


def test_repair_fixes_only_listed_sentences_and_lists_claims_in_the_system_prompt(con, data_dir):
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
    client, calls = claude_with_system(lambda _: fixes)
    assert repair.repair(con, "k", found, [], client=client) == 2
    text = path.read_text()
    assert "The lake rises about a metre in the rains. [c:r003]" in text and NOTE_ONLY not in text
    system, user = calls[0]
    assert "good_to_know" not in text and "v001 Boats leave the jetty." in system
    assert "v002" not in system and "All claim ids" not in user
    assert "Checker's suggestion" not in user and "partly: two metres not backed" in user
    assert con.execute("SELECT cost_usd FROM runs WHERE step = 'repair'").fetchone()[0] == 0.01


def test_close_repairs_flags_and_free_checks_once_then_reviews_and_reports(con, data_dir):
    path = setup(con, data_dir)
    item = {"passed": True, "failures": []}
    told = {
        "checklist": {f"K{i}": item for i in range(1, 10)},
        "reader_questions": [],
        "repeats": [{"first": "Field 3 lies low and wet all the year round.", "second": "Again, field 3 lies low"}],
    }

    def reply(prompt: str) -> dict:
        if prompt.startswith("Story"):
            return told
        if "Problems to fix" in prompt:
            assert "repeat" not in prompt.split("The sentences you may change")[0]
            return {
                "fixes": [
                    {
                        "key": verify.sentence_key(PARTLY),
                        "action": "rewrite",
                        "text": "The weir holds the lake. [c:r002]",
                    }
                ]
            }
        keys = re.findall(r"^- ([0-9a-f]{12}) \[", prompt, re.M)
        return {"sentences": [{"key": k, "verdict": "supported"} for k in keys]}

    client, calls = claude_with_system(reply)
    checked, fixed, report, left = gaps.close(
        con, "k", http=None, reuse=verify.latest_results(con, "k"), reviser=client, checker=client, reviewer=client
    )
    assert fixed == 1 and "The weir holds the lake. [c:r002]" in path.read_text()
    verify_calls = [u for _, u in calls if "Sentences, each with its key" in u]
    assert len(verify_calls) == 1 and "The weir holds the lake. [c:r002]" in verify_calls[0]
    assert "Field 0" not in verify_calls[0]
    assert sum("Problems to fix" in u for _, u in calls) == 2 and sum(u.startswith("Story") for _, u in calls) == 1
    assert {g.kind for g in left} >= {"repeat", "length", "visit"} and "partly" not in report.read_text().split("##")[1]


def test_uncovered_lists_the_plan_questions_no_claim_answers():
    from tests.test_story import PLAN

    assert read.uncovered(PLAN, [claim("Pumps run.", ["q2"])]) == {
        "q1": "Is the rice safe?",
        "q3": "[land_and_water] Why is the land so low?",
    }


def test_report_lists_what_is_left_for_the_editor(con, data_dir):
    setup(con, data_dir)
    found = gaps.find(con, "k")
    path = gaps.report("k", "text", found, found[:1], 0, [])
    assert "Still open: 1." in path.read_text()
    assert json.loads(path.with_suffix(".json").read_text())["left"][0]["kind"] == "evidence"


def test_list_like_takes_the_quoted_paragraph():
    from atlas import gaps
    from atlas.verify import sentence_key

    text = (
        "---\ntitle: T\n---\n## Change\n\nThe pumping has not stopped. [c:r1] A project began in 2023. [c:r2]\n\n"
        "Other para here. [c:r3]\n\n## Questions readers ask\n\n**Why?** Because. [c:r4]\n"
    )
    found = gaps.list_like(
        text, ["The pumping has not stopped. ... A project began", "The Questions section is a list"]
    )
    assert [g.kind for g in found] == ["flow"]
    assert found[0].keys == [
        sentence_key("The pumping has not stopped. [c:r1]"),
        sentence_key("A project began in 2023. [c:r2]"),
    ]
