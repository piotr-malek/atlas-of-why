import json
import subprocess

from atlas import llm, notes, research, review
from atlas.webtext import Page

PAGE = Page(
    url="https://example.org/ponds",
    title="Ponds",
    text="The canals carry sewage east. The ponds hold about 4,000 hectares of fish farms. Fish eat the plankton.",
    kind="html",
)


def found(quote: str, url: str = PAGE.url) -> research.Found:
    return research.Found(
        claim="The fish farms cover about 4,000 hectares.",
        url=url,
        title="Ponds",
        quote=quote,
        source_kind="general",
        topic="land_and_water",
    )


def test_check_keeps_quotes_on_the_page_and_rejects_changed_numbers(monkeypatch):
    monkeypatch.setattr(research, "fetch", lambda http, url: PAGE if url == PAGE.url else None)
    kept, rejected = research.check(
        [
            found("The ponds hold about 4,000 hectares of fish farms."),
            found("The ponds hold about 5,000 hectares of fish farms."),
            found("The ponds hold about 4,000 hectares of fish farms.", url="https://example.org/gone"),
        ],
        http=None,
    )
    assert len(kept) == 1 and "4,000" in kept[0]["span"]
    assert [r["reason"] for r in rejected] == ["numbers changed: 5000", "page not fetchable"]


def test_load_replaces_the_questions_claims_with_one_group_per_claim(con):
    kept = [{**found("q").model_dump(), "span": "s", "score": 100.0}] * 2
    research.load(con, "q1", kept, [])
    research.load(con, "q1", kept, [{**found("bad").model_dump(), "reason": "not found", "score": 40}])
    groups = con.execute("SELECT id, status, families FROM claim_groups ORDER BY id").fetchall()
    assert groups == [("q1:r001", "single_source", ["other"]), ("q1:r002", "single_source", ["other"])]
    assert con.execute("SELECT count(*) FROM sources").fetchone()[0] == 1
    assert con.execute("SELECT count(*) FROM claim_rejections").fetchone()[0] == 1


def test_review_writes_the_checklist_and_open_questions(con, data_dir):
    path = data_dir / "workbench" / "drafts" / "pond.md"
    path.parent.mkdir(parents=True)
    path.write_text("---\ntitle: Why ponds?\n---\n\n## Opening\n\nPonds. [c:r001]\n")
    con.execute("INSERT INTO entries (slug, question_id, status, path) VALUES ('pond', 'q1', 'draft', ?)", [str(path)])
    item = {"passed": True, "failures": []}
    reply = {
        "checklist": {f"K{i}": item for i in range(1, 10)} | {"K5": {"passed": False, "failures": ["Ponds."]}},
        "reader_questions": [{"question": "Does it smell?", "answered": "no", "importance": "high"}],
    }

    def run(cmd, **kwargs):
        out = {"is_error": False, "structured_output": reply, "usage": {}}
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(out), stderr="")

    report, result = review.review(con, "pond", client=llm.ClaudeCode(runner=run))
    text = report.read_text()
    assert "Checklist 8 of 9 passed" in text
    assert "❌ K5" in text and "high, answered no: Does it smell?" in text


def test_link_wraps_the_anchor_once_and_build_points_it_at_the_note_page():
    from atlas import entries

    body, done = notes.link("The ponds do not smell much. [c:r001]", "do not smell", "sewage-ponds")
    assert done and body == "The ponds [do not smell](note:sewage-ponds) much. [c:r001]"
    assert notes.link(body, "ponds", "sewage-ponds") == (body, False)
    assert notes.linked(body) == ["sewage-ponds"]
    assert entries.collapse_questions("## Change\n\nA.\n\n## Questions readers ask\n\n**Q?** A.\n\n**R?** B.") == (
        '## Change\n\nA.\n\n<section class="questions" id="ask">\n\n## Questions readers ask\n\n'
        '<details class="qa">\n<summary>Q?</summary>\n\nA.\n\n</details>\n\n'
        '<details class="qa">\n<summary>R?</summary>\n\nB.\n\n</details>\n\n</section>'
    )


def test_a_note_cites_its_claims_by_stored_id_and_every_sentence_carries_one():
    text = "Hard rock stores little water. Wells run dry. [c:2] Cracks hold some. [c:1, 3]"
    assert (
        notes.cite(text)
        == "Hard rock stores little water. [c:r002] Wells run dry. [c:r002] Cracks hold some. [c:r001,r003]"
    )


def test_notes_read_by_gemma_write_from_checked_claims_and_link(con, data_dir, monkeypatch):
    from atlas import read
    from tests.test_story import claim, claude

    path = data_dir / "workbench" / "drafts" / "pond.md"
    path.parent.mkdir(parents=True)
    path.write_text("---\ntitle: Why ponds?\n---\n\n## Opening\n\nThe sewage ponds do not smell much. [c:r001]\n")
    con.execute("INSERT INTO entries (slug, question_id, status, path) VALUES ('pond', 'q1', 'draft', ?)", [str(path)])
    plans = {
        "notes": [
            {
                "slug": "sewage-ponds",
                "title": "Why don't sewage ponds smell?",
                "anchor": "do not smell",
                "questions": ["What do algae do?", "What do bacteria do?"],
                "wikipedia": ["Waste stabilization pond"],
                "leads": [{"url": "https://fao.org/ponds", "title": "Ponds", "why": "", "answers": ["n1"]}],
            },
            {"slug": "thin-note", "title": "Thin?", "anchor": "ponds", "questions": ["Why?"]},
        ]
    }
    read_calls = []

    def fake_read(con, question, plan, pages, **kwargs):
        read_calls.append((question.id, [p.url for p in pages], kwargs["asks"]))
        n = 4 if question.id == "note-sewage-ponds" else 1
        return [claim(f"Algae make oxygen {i}.", ["n1"]) for i in range(n)], []

    monkeypatch.setattr(read, "read", fake_read)

    def reply(prompt: str) -> dict:
        if prompt.startswith("Note:"):
            assert 'r004: Algae make oxygen 3.\n    "Algae make oxygen 3."' in prompt
            return {"text": "Algae make oxygen for the bacteria. [c:r001,r002]"}
        return plans

    client, calls = claude(reply)
    report = notes.write_notes(con, "pond", client=client, http=object())
    assert report == [
        {"slug": "sewage-ponds", "new": True, "claims": 4, "rejected": 0, "linked": True},
        {"slug": "thin-note", "new": False, "skipped": "1 claims", "title": "Thin?", "anchor": "ponds"},
    ]
    assert read_calls[0][1] == ["https://en.wikipedia.org/wiki/Waste_stabilization_pond", "https://fao.org/ponds"]
    assert read_calls[0][2] == {"n1": "What do algae do?", "n2": "What do bacteria do?"}
    note = (data_dir / "workbench" / "notes" / "sewage-ponds.md").read_text()
    assert "Algae make oxygen for the bacteria. [c:r001,r002]" in note
    assert "[do not smell](note:sewage-ponds)" in path.read_text()
    assert con.execute("SELECT count(*) FROM claim_groups WHERE question_id = 'note-sewage-ponds'").fetchone()[0] == 4


def test_balanced_takes_claims_in_turn_from_each_question():
    from tests.test_story import claim

    kept = [claim(f"a{i}", ["n1"]) for i in range(5)] + [claim("b0", ["n2"]), claim("both", ["n1", "n2"])]
    assert [c["claim"] for c in notes.balanced(kept, ["n1", "n2"], 4)] == ["a0", "b0", "a1", "both"]
