import json
import subprocess

from test_story import FakeOllama, claim, load_question

from atlas import draft, gaps, llm, quotes, read, research, scenes, webtext
from atlas.http import CachedResponse

BOOK = "\n\n".join(["Preface and thanks to the printer."] * 3000 + ["A crocodile fell into the well at night."])


class NoHttp:
    pass


def scene(text, quote):
    return {"claims": [{"question_ids": ["s6"], "claim": text, "quote": quote}]}


def test_scenes_are_searched_read_checked_and_kept_when_the_claims_reload(con, monkeypatch):
    question = load_question(con)
    lead = {"url": "https://example.org/book", "title": "Travels", "why": "Saw it.", "look_for": ["crocodile"]}

    def run(cmd, input, **kwargs):
        assert "eyewitnesses" in cmd[cmd.index("--system-prompt") + 1] and "Kuttanad" in input
        out = {"is_error": False, "structured_output": {"leads": [lead]}, "usage": {}}
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(out), stderr="")

    monkeypatch.setattr(read, "fetch", lambda http, url: webtext.Page(url, "Travels", BOOK, "html"))
    asked = []

    def reader(user):
        asked.append(user)
        return scene("A crocodile fell into a well.", "A crocodile fell into the well at night.")

    done = scenes.collect(con, question, http=NoHttp(), client=llm.ClaudeCode(runner=run), reader=FakeOllama(reader))
    assert done == {"new": 1, "rejected": [], "scenes": 1}
    assert len(asked) == 1 and "crocodile" in asked[0].split("Passage:")[1]

    research.load(con, "q1", [claim("The fields lie low.", [])], [])
    assert not con.execute("SELECT 1 FROM claim_groups WHERE id = 'q1:s001'").fetchone()
    gaps.reload(con, "q1")
    span = con.execute("SELECT source_span FROM claims WHERE group_id = 'q1:s001'").fetchone()[0]
    assert span.endswith("A crocodile fell into the well at night.") and "printer" in span and len(span) < 700
    assert con.execute("SELECT 1 FROM claim_groups WHERE id = 'q1:r001'").fetchone()


def test_hand_found_scenes_keep_their_ids_and_a_wrong_quote_is_refused(con, monkeypatch):
    load_question(con)
    page = webtext.Page("https://example.org/b", "B", "He drank the water. The minister was worried by it.", "html")
    monkeypatch.setattr(research, "fetch", lambda http, url: page)

    def found(text):
        return scenes.Added(claim=text, quote=text, title="B", url=page.url)

    assert scenes.add(con, "q1", [found("He drank the water.")], NoHttp())["new"] == 1
    done = scenes.add(
        con,
        "q1",
        [found("He drank the water."), found("The minister was worried by it."), found("He laughed out loud then.")],
        NoHttp(),
    )
    assert done["new"] == 1 and [r["quote"] for r in done["rejected"]] == ["He laughed out loud then."]
    rows = con.execute("SELECT id, summary FROM claim_groups WHERE id LIKE 'q1:s%' ORDER BY id").fetchall()
    assert rows == [("q1:s001", "He drank the water."), ("q1:s002", "The minister was worried by it.")]


def test_a_scene_keeps_the_lines_around_its_quote():
    page = "One two three. He drank it. Four five six."
    assert quotes.around(page, "He drank it.", 8) == "three. He drank it. Four"
    assert quotes.around(page, "He drank it.", 99) == page


def test_a_scene_marker_is_normalised_like_any_other():
    assert draft.normalise_markers("He drank. [s001, r012]") == "He drank. [c:s001,r012]"


def test_a_plain_text_book_is_read():
    text = ("It is a vast great Plain. " * 40).encode()
    page = webtext.page(CachedResponse("https://example.org/b.txt", 200, {"content-type": "text/plain"}, text, False))
    assert page and page.text.startswith("It is a vast great Plain.")
