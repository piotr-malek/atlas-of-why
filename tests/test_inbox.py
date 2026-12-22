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
    assert inbox._tagged(text, {key: 3}) == "Rice grows here.\nSalt comes in. **[3]**\n\nNew para."
