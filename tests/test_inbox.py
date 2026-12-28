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


def test_rewrite_needs_more_new_sentences_than_old():
    results = [r("a", "supported"), r("b", "supported"), r("c", "partly")]
    assert inbox.rewrite(results, {"a"})
    carried = [r(k, "supported") | {"section": "Questions readers ask"} for k in "defg"]
    assert inbox.rewrite(results + carried, {"a", "d", "e", "f", "g"})
    assert not inbox.rewrite(results, {"a", "b"})
    assert not inbox.rewrite(results, None)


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
    assert "Settled by Claude: 0 changed, 1 kept" in out and "Objection: too strong" in out
    assert "Claude's reason: fair" in out and "\nRice grows here.\nIt is odd.\n" in out
    assert "To decide" not in out


def test_mark_reviewed_keeps_others(tmp_path, monkeypatch):
    monkeypatch.setattr(inbox, "workbench", lambda: tmp_path)
    inbox.mark_reviewed("a", "h1")
    inbox.mark_reviewed("b", "h2")
    assert inbox._reviewed() == {"a": "h1", "b": "h2"}


def test_page_quotes_the_source_and_marks_a_reason_without_a_quote():
    text = "---\ntitle: T\n---\n## Opening\n\nRice grows here. [c:r1]\n"
    key = sentence_key("Rice grows here. [c:r1]")
    quotes = [
        {"ref": "r1", "title": "Page", "url": "https://x.org", "quote": "ধান এখানে হয়", "translation": "Rice grows here"}
    ]
    results = [r(key, "partly") | {"problem": "too strong", "quotes": quotes}]
    state = {"line": "x", "approved": None, "results": results}
    out = inbox.page("t", text, state, [], [], inbox.accepted(results, {key: "fair"}))
    assert "`r1` [Page](https://x.org): “ধান এখানে হয়”" in out and "In English: “Rice grows here”" in out
    assert "Claude's reason (quotes no source: judge by the source text below): fair" in out
    out = inbox.page("t", text, state, [], [], inbox.accepted(results, {key: 'r1: "Rice grows here"'}))
    assert "Claude's reason: r1" in out


def test_page_puts_the_question_first_and_folds_what_claude_changed():
    text = "---\ntitle: T\n---\n## Opening\n\nSeven people died. [c:r1]\n"
    key = sentence_key("Seven people died. [c:r1]")
    results = [r(key, "partly") | {"problem": "one source says six", "sentence": "Seven people died. [c:r1]"}]
    log = {
        key: {"action": "ask", "ask": "sensitive", "reason": "r1 says six", "text": "Six or seven died. [c:r1]"},
        "old": {
            "action": "rewrite",
            "sentence": "All fled. [c:r1]",
            "problem": "all",
            "reason": "",
            "text": "Most fled.",
        },
    }
    out = inbox.page("t", text, {"line": "x", "approved": None, "results": results}, results, [], [], log)
    assert "1. 🟡 S · deaths, safety or blame" in out and "The choice: r1 says six" in out
    assert "Claude suggests: Six or seven died." in out and "Seven people died. **[1]**" in out
    assert (
        out.index("To decide")
        < out.index("Full story")
        < out.index("Before: All fled.")
        < out.index("After: Most fled.")
    )


def test_new_prs_open_only_for_named_entries(tmp_path, monkeypatch):
    folder = tmp_path / "to-review"
    folder.mkdir()
    for name in ("a", "b", "c"):
        (folder / f"{name}.md").write_text(name)
    calls = []

    def gh(*args):
        calls.append(args)
        return '[{"number": 7, "headRefName": "review/c"}, {"number": 8, "headRefName": "review/gone"}]'

    monkeypatch.setattr(inbox, "workbench", lambda: tmp_path)
    monkeypatch.setattr(inbox, "_git", lambda *args, env=None: "")
    monkeypatch.setattr(inbox, "_commit_page", lambda slug, path, parent: "commit")
    monkeypatch.setattr(inbox, "_gh", gh)
    assert [line.split()[0] for line in inbox.sync_prs(["a"])] == ["opened"]
    assert not any("close" in c for c in calls)
    assert inbox.sync_prs() == ["updated #7 (c)", "closed #8 (gone)"]
