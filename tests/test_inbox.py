from atlas import inbox
from atlas.verify import sentence_key


def r(key, verdict):
    return {"key": key, "verdict": verdict, "section": "S", "sentence": "x", "problem": "", "fix": ""}


def test_items_new_story_lists_only_open_flags():
    results = [r("a", "supported"), r("b", "partly"), r("c", "unsupported")]
    assert [x["key"] for x in inbox.items(results, None, {"c": "ok"})] == ["b"]


def test_items_live_story_adds_new_sentences():
    results = [r("a", "supported"), r("b", "supported"), r("c", "partly")]
    assert [x["key"] for x in inbox.items(results, {"a", "c"}, {})] == ["b", "c"]


def test_tagged_strips_markers_and_numbers_items():
    text = "Rice grows here. [c:r1] Salt comes in. [c:r2]\n\nNew para."
    key = sentence_key("Salt comes in. [c:r2]")
    assert inbox._tagged(text, {key: "3"}) == "Rice grows here.\nSalt comes in. **[3]**\n\nNew para."


def test_accepted_carries_the_reason():
    results = [r("a", "partly"), r("b", "supported")]
    assert inbox.accepted(results, {"a": "fair paraphrase"}) == [results[0] | {"reason": "fair paraphrase"}]


def test_page_marks_every_line_and_lists_accepted():
    text = "---\ntitle: T\n---\n## Opening\n\nRice grows here. [c:r1] It is odd.\n"
    a, b = sentence_key("Rice grows here. [c:r1]"), sentence_key("It is odd.")
    results = [r(a, "partly") | {"problem": "too strong"}, r(b, "no_claim")]
    kept = inbox.accepted(results, {a: "fair"})
    out = inbox.page("t", text, {"line": "x", "approved": None, "results": results}, [], [], kept)
    assert "A1. ✋ S" in out and "Checker: too strong" in out and "Claude's reason: fair" in out
    assert "✋ Rice grows here. **[A1]**" in out and "· It is odd." in out


def test_mark_reviewed_keeps_others(tmp_path, monkeypatch):
    monkeypatch.setattr(inbox, "workbench", lambda: tmp_path)
    inbox.mark_reviewed("a", "h1")
    inbox.mark_reviewed("b", "h2")
    assert inbox._reviewed() == {"a": "h1", "b": "h2"}
