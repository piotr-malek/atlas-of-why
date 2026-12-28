import json
import re

import yaml

from atlas import entries, settle, verify
from tests.test_story import claude, load_question

LOW = "The fields lie up to 2 m below sea level. [c:r001]"
WIDE = "Farmers everywhere pump the fields dry before sowing. [c:r002]"
LINKED = "So a farmer has to pump to save the lake. [c:r002,r003]"
TRUE = "Farmers pump the fields dry before sowing. [c:r002]"


def setup(con, data_dir, *sentences):
    load_question(con)
    path = data_dir / "workbench" / "drafts" / "k.md"
    path.parent.mkdir(parents=True)
    path.write_text("---\ntitle: K\n---\n\n## Opening\n\n" + " ".join(sentences) + "\n")
    con.execute("INSERT INTO entries (slug, question_id, status, path) VALUES ('k', 'q1', 'draft', ?)", [str(path)])
    return path


def model(first=(), second=(), rulings=None, holds=True):
    """Fake checkers that dispute the given sentences, a settler with fixed rulings and an auditor."""

    def reply(prompt: str) -> dict:
        if "Disputed sentences" in prompt:
            keys = re.findall(r"^- ([0-9a-f]{12}) \|", prompt, re.M)
            return {"rulings": [{"key": k, **rulings[k]} for k in keys]}
        if "Defended sentences" in prompt:
            keys = re.findall(r"^- ([0-9a-f]{12}) \|", prompt, re.M)
            return {"audits": [{"key": k, "holds": holds, "why": None if holds else "two facts joined"} for k in keys]}
        context = "(key | citations | sentence)" in prompt
        keys = re.findall(r"^- ([0-9a-f]{12}) [\[|]", prompt, re.M)
        bad = {verify.sentence_key(s) for s in (second if context else first)}
        words = ("fact", "ok") if context else ("partly", "supported")
        return {"sentences": [{"key": k, "verdict": words[k not in bad], "problem": "too wide"} for k in keys]}

    return claude(reply)


def test_a_dispute_only_the_second_checker_sees_is_fixed_and_checked_again(con, data_dir):
    path = setup(con, data_dir, LOW, WIDE)
    fix = {"action": "rewrite", "text": TRUE, "reason": 'r002 says "Farmers pump the fields dry"'}
    client, _ = model(second=[WIDE], rulings={verify.sentence_key(WIDE): fix})
    done = settle.settle(con, "k", client=client)
    assert done == {"sentences": 2, "changed": 1, "kept": 0, "to_decide": 0}
    assert TRUE in path.read_text() and "everywhere" not in path.read_text()
    assert entries.get(con, "k").status == "verified"
    assert settle.settled("k")[verify.sentence_key(WIDE)]["text"] == TRUE


def test_a_defence_the_auditor_rejects_never_becomes_an_override(con, data_dir):
    setup(con, data_dir, LOW, LINKED)
    keep = {"action": "keep", "reason": 'r002 says "Farmers pump the fields dry before sowing"'}
    client, calls = model(first=[LINKED], rulings={verify.sentence_key(LINKED): keep}, holds=False)
    done = settle.settle(con, "k", client=client)
    assert done["kept"] == 0 and done["to_decide"] == 1 and verify.overrides("k") == {}
    assert any("an auditor says the defence doesn't hold: two facts joined" in c for c in calls)
    assert entries.get(con, "k").status != "verified"


def test_a_sound_defence_is_kept_and_a_stock_reason_is_disputed_again(con, data_dir):
    setup(con, data_dir, LOW, TRUE)
    key = verify.sentence_key(TRUE)
    folder = data_dir / "workbench" / "overrides"
    folder.mkdir()
    (folder / "k.yaml").write_text(yaml.safe_dump({key: "read against the source and kept"}))
    keep = {"action": "keep", "reason": 'r002 says "Farmers pump the fields dry before sowing"'}
    client, _ = model(first=[TRUE], rulings={key: keep})
    assert settle.settle(con, "k", client=client)["kept"] == 1
    assert verify.overrides("k") == {key: keep["reason"]}
    assert entries.get(con, "k").status == "verified"


def test_a_question_for_piotr_stays_open(con, data_dir):
    setup(con, data_dir, LOW, WIDE)
    ask = {"action": "ask", "ask": "sensitive", "reason": "r002 does not say who", "text": TRUE}
    client, _ = model(first=[WIDE], rulings={verify.sentence_key(WIDE): ask})
    assert settle.settle(con, "k", client=client)["to_decide"] == 1
    results = json.loads(verify.verify(con, "k", client=client).with_suffix(".json").read_text())
    assert [r["verdict"] for r in results] == ["supported", "partly"]


def test_reasons_and_rewrites_are_checked_against_the_passages():
    assert settle.bad_reason('It says "rice is safe"', ["Rice is grown here"], []).startswith("these quotes")
    assert settle.bad_reason("Fair paraphrase", ["Rice is grown here"], []) == "the reason quotes no source passage"
    assert settle.bad_reason('It says "Rice is grown"', ["Rice is grown here"], []) is None
    assert settle.bad_reason("No source says this: plain framing", [], []) is None
    assert "unknown ids" in settle.bad_rewrite("Rice. [c:r1]", "Rice. [c:r9]", {"r1"})
    assert "words longer" in settle.bad_rewrite("Rice. [c:r1]", "Rice " + "and more " * 8 + "[c:r1]", {"r1"})
