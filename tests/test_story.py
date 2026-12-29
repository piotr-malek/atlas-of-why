import json
import re
import subprocess

import pytest

from atlas import dig, draft, entries, lint, llm, repair, research, verify
from atlas import plan as plans

PLAN = plans.Plan(
    main_why="Why rice below sea level?",
    sections=[plans.Section(key="land_and_water", whys=["q3: Why is the land so low?"])],
    questions=[
        plans.ReaderQuestion(id="q1", q="Is the rice safe?", kind="sceptic"),
        plans.ReaderQuestion(id="q2", q="Who pays for the pumps?", kind="sceptic"),
    ],
    glosses=["kayal"],
)


def claude(reply_for):
    calls = []

    def run(cmd, input, **kwargs):
        calls.append(input)
        out = {"is_error": False, "structured_output": reply_for(input), "usage": {}}
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(out), stderr="")

    return llm.ClaudeCode(runner=run), calls


def claim(text: str, answers: list[str]) -> dict:
    return {
        "claim": text,
        "url": "https://example.org/kuttanad",
        "title": "Kuttanad",
        "quote": text,
        "source_kind": "scholarly",
        "answers": answers,
        "span": text,
        "score": 100.0,
    }


def load_question(con):
    con.execute(
        "INSERT INTO hotspots (qid, country, label, enwiki_title, lat, lon) "
        "VALUES ('Q1435109', 'IN', 'Kuttanad', 'Kuttanad', 9.4, 76.4)"
    )
    con.execute(
        "INSERT INTO questions (id, qid, season_id, text, hook) VALUES "
        "('q1', 'Q1435109', 's01', 'Why do farmers in Kuttanad grow rice below sea level?', 'Fields below the lake')"
    )
    research.load(
        con,
        "q1",
        [
            claim("The fields lie up to 2 m below sea level.", ["q3"]),
            claim("Farmers pump the fields dry before sowing.", ["q2", "q3"]),
            claim("Kayal means a backwater lake.", []),
        ],
        [],
    )
    return dig.load(con, "q1")


def test_plan_ids_include_the_section_whys():
    assert plans.question_ids(PLAN) == {
        "q1": "Is the rice safe?",
        "q2": "Who pays for the pumps?",
        "q3": "[land_and_water] Why is the land so low?",
    }
    assert plans.section_of(PLAN) == {"q3": "land_and_water"}


def test_the_fact_sheet_groups_claims_by_the_question_they_answer(con):
    load_question(con)
    sheet, not_found = draft.fact_sheet(con, "q1", plans.question_ids(PLAN))
    assert not_found == ["q1"]
    q3 = sheet.split("q3:")[1].split("context")[0]
    assert "r001" in q3 and "r002" in q3
    assert "r003" in sheet.split("context and glosses:")[1]


CHOICE = {
    "title": "Why do farmers in Kuttanad grow rice below sea level?",
    "whys": [
        {"why": "Why so low?", "ids": ["r001"]},
        {"why": "Who pumps?", "ids": ["r002"]},
        {"why": "What if it stops?", "ids": ["r002"]},
    ],
    "open_scene": "Farmers pump at dawn (r002)",
    "return_to_scene": "The pumps again (r002)",
    "route": ["Why so low?", "Who pumps?", "What if it stops?"],
    "spine": "Low land, pumps, rice.",
    "scale": "2 m below the sea (r001)",
    "people": ["Farmers pump before sowing (r002)"],
    "ending": "The pumps run (r002)",
    "ids": ["r001", "r002", "r999"],
    "confusable": [],
}


def story_client(
    story: dict,
    told: dict,
    stops: list[dict] = (),
    mended: dict | None = None,
    winner=lambda p: 1,
    grade=lambda why, prompt: "full",
):
    def reply(prompt: str) -> dict:
        if "from the story alone" in prompt:
            whys = [w["why"] for w in CHOICE["whys"]]
            return {"answers": [{"why": w, "answer": "Because.", "grade": grade(w, prompt)} for w in whys]}
        if "Decide the story, then choose." in prompt:
            return CHOICE
        if "You have already decided the story" in prompt:
            return story
        if "The draft with its reader questions" in prompt:
            return told
        if "Where the first reader was stopped" in prompt:
            return mended
        if "VERSION 1" in prompt:
            return {"winner": winner(prompt), "reason": "It starts better."}
        assert "You have read the whole page once" in prompt
        return {"stops": list(stops)}

    return claude(reply)


def kuttanad_story() -> dict:
    return {
        "route": ["Why so low?", "Who pumps?", "What if it stops?"],
        "spine": "Low land, pumps, rice.",
        "title": "Why do farmers in Kuttanad grow rice below sea level?",
        "dek": "Fields below the lake.",
        "opening": "Farmers pump the fields dry. Then they sow. [c:r002]",
        "sections": [
            {"heading": "Lower than the sea", "text": "The fields lie below sea level. [c:r001]"},
            {"heading": "## Who pumps?", "text": "Farmers pump. They sow. [c:r002]"},
            {"heading": "If the pumps stop", "text": "Pumps run. [c:r002]"},
        ],
        "questions": [{"q": "Who pays for the pumps?", "a": "Nobody says. Farmers pump. [c:r002]"}],
        "figures": [
            {"value": "2 m", "label": "below sea level", "claims": ["r001"]},
            {"value": "a value far too long", "label": "dropped", "claims": ["r001"]},
        ],
        "notice": ["Pumps on the dykes. [c:r002]"],
        "open_questions": ["Is the rice safe?"],
    }


def edited(story: dict, **changes) -> dict:
    questions = [{"q": q, "a": "Farmers do. [c:r002]"} for q in ("Who pays?", "Who sows?", "Who pumps at night?")]
    return {k: story[k] for k in ("title", "dek", "opening", "sections")} | {"questions": questions} | changes


def test_write_story_saves_figures_spine_and_a_marker_on_every_factual_sentence(con):
    question = load_question(con)
    story = kuttanad_story()
    client, calls = story_client(story, edited(story, dek="Told shorter."))
    path = draft.write_story(con, question, PLAN, client=client)
    text = path.read_text()
    assert "q3: Why is the land so low?" in calls[0] and "- q1: Is the rice safe?" in calls[1]
    assert "Farmers pump the fields dry. [c:r002] Then they sow. [c:r002]" in text
    assert len(calls) == 5 and all("Farmers pump the fields dry before sowing." in c for c in calls[:3])
    assert "dek: Told shorter." in text
    assert "spine: Low land, pumps, rice." in text
    assert (
        "\n## Lower than the sea\n" in text and "\n## Who pumps?\n\nFarmers pump. [c:r002] They sow. [c:r002]" in text
    )
    assert "Land and water" not in text
    assert "value: 2 m" in text and "far too long" not in text
    assert entries.get(con, path.stem).status == "draft"


def test_the_writer_and_the_editor_see_only_the_chosen_facts(con):
    question = load_question(con)
    story = kuttanad_story()
    client, calls = story_client(story, edited(story))
    draft.write_story(con, question, PLAN, client=client)
    pick, write, tell, cold, whys = calls
    assert "Kayal means a backwater lake." in pick
    assert "Kayal means a backwater lake." not in write + tell
    assert "r999" not in write.split("The facts you chose")[1]
    assert "The ending: The pumps run (r002)" in tell and "Who pays for the pumps?" in tell
    assert "[c:" not in cold and "Who pumps at night?" in cold
    assert "1. Why so low?" in whys and "[c:" not in whys and "Who pumps at night?" not in whys
    assert "- Why so low? (r001)" in tell


def test_a_choice_without_one_known_claim_stops_the_run(con):
    question = load_question(con)
    whys = [w | {"ids": ["r999"]} for w in CHOICE["whys"]]
    client, _ = claude(lambda prompt: CHOICE | {"ids": ["r999"], "whys": whys})
    with pytest.raises(ValueError, match="none of the chosen claim ids"):
        draft.write_story(con, question, PLAN, client=client)


def test_places_that_stop_the_first_reader_are_mended(con):
    question = load_question(con)
    story = kuttanad_story()
    stop = {"quote": "Told shorter.", "kind": "no_scale", "missing": "Shorter than what?"}
    client, calls = story_client(story, edited(story), [stop], edited(story, dek="Two metres below the sea."))
    text = draft.write_story(con, question, PLAN, client=client).read_text()
    assert len(calls) == 6 and '- no_scale: "Told shorter." Shorter than what?' in calls[5]
    assert "dek: Two metres below the sea." in text


@pytest.mark.parametrize("repaired", [True, False])
def test_a_why_without_its_cause_is_mended_and_what_stays_open_is_recorded(con, repaired):
    question = load_question(con)
    story = kuttanad_story()

    def grade(why: str, prompt: str) -> str:
        return "half" if why == "Why so low?" and not (repaired and "The mended text." in prompt) else "full"

    client, calls = story_client(story, edited(story), mended=edited(story, dek="The mended text."), grade=grade)
    text = draft.write_story(con, question, PLAN, client=client).read_text()
    assert '- why: "Why so low?" The story gives only: Because.' in calls[5]
    assert len(calls) == 7 and "The mended text." in text
    assert lint.split_entry(text)[0]["whys_left"] == ([] if repaired else ["Why so low?"])


@pytest.mark.parametrize(("new_wins", "name"), [(True, "q1.md"), (False, "q1.regenerated.md")])
def test_a_redraft_replaces_the_old_text_only_if_it_wins_the_comparison(con, new_wins, name):
    question = load_question(con)
    story = kuttanad_story()
    client, _ = story_client(story, edited(story, dek="The old text."))
    old = draft.write_story(con, question, PLAN, client=client)
    prefer = "The new text." if new_wins else "The old text."
    client, calls = story_client(
        story,
        edited(story, dek="The new text."),
        winner=lambda p: 1 if prefer in p.split("VERSION 2")[0] else 2,
    )
    path = draft.write_story(con, question, PLAN, refresh=True, client=client)
    assert path.name == name.replace("q1", old.stem) and "The new text." in path.read_text()
    assert ("The old text." in old.read_text()) is not new_wins
    assert sum("VERSION 1" in c for c in calls) == 4


def test_a_tie_keeps_the_old_text():
    assert not draft.wins([(True, ""), (True, ""), (False, ""), (False, "")])
    assert draft.wins([(True, ""), (True, ""), (True, ""), (False, "")])


def test_the_reader_sees_no_markers_and_no_note_links():
    text = "Water [runs down](note:tank-cascades). [c:r001,r002] It rests. [c:d.x.y]\n"
    assert draft.plain(text) == "Water runs down. It rests.\n"


def test_repair_changes_only_the_flagged_body_sentences():
    body = "The ponds are deep. [c:r1] Fish eat. [c:r2] Odd. [c:r3]\n"
    text = f"---\ntitle: The ponds are deep.\n---\n\n## Opening\n\n{body}"
    fixes = [
        repair.Fix(key="a", action="rewrite", text="The ponds are shallow. [c:r1]"),
        repair.Fix(key="b", action="delete"),
        repair.Fix(key="zz", action="delete"),
    ]
    new, done = repair.apply(text, {"a": "The ponds are deep. [c:r1]", "b": "Odd. [c:r3]"}, fixes)
    assert done == 2
    assert new.startswith("---\ntitle: The ponds are deep.\n---")
    assert "The ponds are shallow. [c:r1] Fish eat. [c:r2]\n" in new and "Odd" not in new


def test_repair_keeps_a_reader_question_split_into_the_sentence():
    text = "---\ntitle: x\n---\n\n**Is it safe? What about 2018?** Not fully. [c:r1] Floods come. [c:r1]\n"
    old = "What about 2018?** Not fully. [c:r1]"
    new, done = repair.apply(text, {"a": old}, [repair.Fix(key="a", action="rewrite", text="Rarely. [c:r1]")])
    assert done == 1
    assert "**Is it safe? What about 2018?** Rarely. [c:r1] Floods come. [c:r1]" in new
    new, _ = repair.apply(text, {"a": old}, [repair.Fix(key="a", action="delete")])
    assert "**Is it safe? What about 2018?** Floods come. [c:r1]" in new
    new, _ = repair.apply(text, {"a": old}, [repair.Fix(key="a", action="rewrite", text="Floods come. [c:r1]")])
    assert "**Is it safe? What about 2018?** Floods come. [c:r1]\n" in new


def test_verify_rechecks_only_changed_sentences_and_their_neighbours(con, data_dir):
    load_question(con)
    path = data_dir / "workbench" / "drafts" / "k.md"
    path.parent.mkdir(parents=True)
    path.write_text(
        "---\ntitle: K\n---\n\n## Opening\n\nThe fields lie low. [c:r001] Farmers pump. [c:r002]\n\n"
        "## Change\n\nRain falls. [c:r001] Then [mud builds up](note:mud). [c:r002]\n"
    )
    con.execute("INSERT INTO entries (slug, question_id, status, path) VALUES ('k', 'q1', 'draft', ?)", [str(path)])

    def verdicts(prompt: str) -> dict:
        keys = re.findall(r"^- ([0-9a-f]{12}) \[", prompt, re.M)
        return {"sentences": [{"key": k, "verdict": "supported"} for k in keys]}

    client, calls = claude(verdicts)
    verify.verify(con, "k", client=client)
    path.write_text(
        path.read_text().replace("Farmers pump.", "Farmers pump the water out.").replace("note:mud", "note:silt")
    )
    second = json.loads(verify.verify(con, "k", client=client).with_suffix(".json").read_text())
    assert len(calls) == 2 and "Farmers pump the water out." in calls[1] and "The fields lie low." in calls[1]
    assert "Rain falls." not in calls[1] and "mud builds up" not in calls[1]
    assert [r["verdict"] for r in second] == ["supported"] * 4


class FakeOllama:
    settings = {"num_ctx": 12288, "temperature": 0.2, "embed": "bge-m3", "embed_batch": 16}

    def __init__(self, replies):
        self.replies = replies

    def model_for(self, step):
        return "gemma"

    def chat(self, model, system, user, schema, num_ctx, temperature):
        return {"message": {"content": json.dumps(self.replies(user))}, "prompt_eval_count": 1, "eval_count": 1}

    def embed(self, model, texts):
        return [[1.0, 0.0] if "pump" in t else [0.0, 1.0] for t in texts]


def test_read_keeps_quoted_claims_tags_their_section_and_drops_duplicates(con, monkeypatch):
    from atlas import embed, read

    question = load_question(con)
    page = read.Page(url="https://example.org/k", title="K", text="Farmers pump the fields dry. The land is low.")

    def replies(user):
        return {
            "claims": [
                {"question_ids": ["q3"], "claim": "Farmers pump the fields.", "quote": "Farmers pump the fields dry."},
                {"question_ids": ["q2"], "claim": "They pump water out.", "quote": "Farmers pump the fields dry."},
                {"question_ids": ["q1"], "claim": "The rice is safe.", "quote": "The rice is perfectly safe to eat."},
            ]
        }

    fake = FakeOllama(replies)
    monkeypatch.setattr(embed, "Ollama", lambda: fake)
    kept, rejected = read.read(con, question, PLAN, [page, page], http=None, client=fake)
    assert [(c["claim"], c["topic"], c["answers"]) for c in kept] == [
        ("Farmers pump the fields.", "land_and_water", ["q3"])
    ]
    assert [r["reason"] for r in rejected] == ["not found in the source"]


def test_read_skips_a_passage_whose_answer_is_cut_off(con, monkeypatch):
    from atlas import embed, read

    question = load_question(con)
    pages = [
        read.Page(url="https://example.org/long", title="L", text="Long page."),
        read.Page(url="https://example.org/k", title="K", text="Farmers pump the fields dry."),
    ]

    class Cut(FakeOllama):
        def chat(self, model, system, user, schema, num_ctx, temperature):
            if "Long page." in user:
                return {"message": {"content": '{"claims": [{"claim": "x",'}, "prompt_eval_count": 1, "eval_count": 1}
            return super().chat(model, system, user, schema, num_ctx, temperature)

    fake = Cut(
        lambda _: {"claims": [{"question_ids": ["q3"], "claim": "Pumps.", "quote": "Farmers pump the fields dry."}]}
    )
    monkeypatch.setattr(embed, "Ollama", lambda: fake)
    kept, rejected = read.read(con, question, PLAN, pages, http=None, client=fake)
    assert [c["claim"] for c in kept] == ["Pumps."]
    assert rejected[0]["url"] == "https://example.org/long" and "unusable" in rejected[0]["reason"]


def test_research_reads_local_sources_and_search_leads_and_replaces_the_claims(con, data_dir, monkeypatch):
    from atlas import gather, read

    question = load_question(con)
    local_doc = gather.Doc(
        kind="wikipedia", url="https://en.wikipedia.org/k", title="K", text="The land is low.", family="wikipedia"
    )
    asked = {}

    def fake_local(con, question, http, *, titles, queries, asks, client=None):
        asked.update(titles=titles, queries=queries, asks=asks)
        return [local_doc]

    monkeypatch.setattr(gather, "local", fake_local)
    monkeypatch.setattr(read, "fetch", lambda http, url: read.Page(url=url, title="Paper", text="Farmers pump water."))
    leads = {"leads": [{"url": "https://journal.org/p", "title": "Paper", "why": "pumps", "answers": ["q2"]}]}
    client, calls = claude(lambda user: leads)

    def replies(user):
        if "The land is low." in user:
            return {"claims": [{"question_ids": ["q3"], "claim": "The land is low.", "quote": "The land is low."}]}
        return {"claims": [{"question_ids": ["q2"], "claim": "Farmers pump.", "quote": "Farmers pump water."}]}

    fake = FakeOllama(replies)
    plan = PLAN.model_copy(update={"wikipedia_titles": ["Polder"], "search_queries": ["Kuttanad pumps"]})
    result = read.research_question(con, question, plan, http=None, client=client, reader=fake)
    assert result == {"pages": 2, "claims": 2, "rejected": 0}
    assert asked["titles"] == ["Polder"] and asked["queries"] == ["Kuttanad pumps"]
    assert "Who pays for the pumps?" in asked["asks"] and len(calls) == 2
    assert "q1: Is the rice safe?" in calls[1] and "q2:" not in calls[1] and "journal.org" in calls[1]
    rows = con.execute("SELECT summary, families, answers FROM claim_groups WHERE question_id = 'q1' ORDER BY position")
    assert rows.fetchall() == [("The land is low.", ["wikipedia"], ["q3"]), ("Farmers pump.", ["other"], ["q2"])]
    assert (data_dir / "workbench" / "research" / "q1.json").exists()


def test_reader_is_gemma_unless_haiku_is_asked_for(monkeypatch):
    from atlas import read

    monkeypatch.delenv("ATLAS_READER", raising=False)
    assert isinstance(read.reader_client(), llm.Ollama)
    monkeypatch.setenv("ATLAS_READER", "haiku")
    client = read.reader_client()
    assert isinstance(client, llm.ClaudeCode) and client.model_for("read") == "haiku"
    monkeypatch.setenv("ATLAS_READER", "gpt")
    with pytest.raises(ValueError, match="unknown reader"):
        read.reader_client()


def test_haiku_reads_passages_in_parallel_and_keeps_page_order(con, monkeypatch):
    import threading

    from atlas import read

    question = load_question(con)
    together = threading.Barrier(2, timeout=10)

    class Haiku(llm.ClaudeCode):
        def chat(self, model, system, user, schema, num_ctx=0, temperature=0, **extra):
            together.wait()
            quote = "Farmers pump the fields dry." if "Farmers" in user else "The land is low."
            claim = {"question_ids": ["q1"], "claim": quote, "quote": quote}
            return {"message": {"content": json.dumps({"claims": [claim]})}}

    monkeypatch.setattr(read, "dedupe", lambda con, question, kept, client=None: kept)
    pages = [
        read.Page(url="https://example.org/a", title="A", text="Farmers pump the fields dry."),
        read.Page(url="https://example.org/b", title="B", text="The land is low."),
    ]
    kept, rejected = read.read(con, question, PLAN, pages, http=None, client=Haiku())
    assert [c["url"] for c in kept] == ["https://example.org/a", "https://example.org/b"]
    assert rejected == []
    assert con.execute("SELECT count(*) FROM runs WHERE step = 'read' AND model = 'haiku'").fetchone()[0] == 2
