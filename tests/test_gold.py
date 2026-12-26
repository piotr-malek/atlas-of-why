from datetime import date

import pytest

from atlas import cli, config, dig, draft, entries, gold

ENTRY = """---
title: Why do farmers in Kuttanad grow rice below sea level?
question_id: gold-kuttanad
point_id: kuttanad
notice:
- Stand on a bund. [c:k02]
---

## Opening

Farming here happens below sea level. [c:k02,k04]

## Land and water

Kuttanad is a river delta. [c:k01]
"""


@pytest.fixture
def imported(con):
    path = gold.entry_path("kuttanad")
    path.parent.mkdir(parents=True)
    path.write_text(ENTRY)
    con.execute(
        "INSERT INTO entries (slug, question_id, point_id, status, path) "
        "VALUES ('kuttanad', 'gold-kuttanad', 'kuttanad', 'draft', 'workbench/drafts/kuttanad.md')"
    )
    return gold.import_entry(con, "kuttanad")


def test_import_registers_the_gold_story_and_its_claims_under_their_own_ids(con, imported):
    assert imported["replaced"] == ("gold-kuttanad", "draft")
    entry = entries.get(con, "kuttanad")
    assert (entry.question_id, entry.status) == ("hand-kuttanad", "draft")
    assert entry.path == gold.entry_path("kuttanad")
    refs = cli._known_refs(con, "hand-kuttanad", None)
    assert {"k01", "k02", "k04"} <= refs and len(refs) == imported["claims"]
    conflict = con.execute("SELECT status, conflict_note FROM claim_groups WHERE id = 'hand-kuttanad:k02'").fetchone()
    assert conflict[0] == "conflicting" and "1.2 to 3.0 m" in conflict[1]

    gold.import_entry(con, "kuttanad")
    assert con.execute("SELECT count(*) FROM claims WHERE question_id = 'hand-kuttanad'").fetchone()[0] == len(refs)
    assert con.execute("SELECT count(*) FROM entry_events WHERE slug = 'kuttanad'").fetchone()[0] == 1


def test_a_gold_story_builds_footnotes_from_the_gold_quotes(con, imported):
    text, claims = entries.build(con, "kuttanad", date(2026, 12, 17))
    assert "below sea level. [^1][^2]" in text
    assert "- Stand on a bund. [^1]" in text and "[c:" not in text
    assert '[^1]: Kuttanad (Wikipedia): "one of the few places in the world where farming' in text
    assert "oldid=1391778436" in text
    assert claims["citations"][0]["group_id"] == "hand-kuttanad:k02"
    assert claims["citations"][0]["claims"][0]["source"]["oldid"] == 1391778436


def test_a_pipeline_draft_leaves_the_gold_entry_alone(con, imported):
    question = dig.Question("gold-kuttanad", "Q1", None, "Why?", "", [], [], "Kuttanad", "IN", None)
    with pytest.raises(ValueError, match="belongs to hand-kuttanad"):
        draft._slug_for(con, question, "kuttanad", "kuttanad", take_over_draft=False)


@pytest.mark.parametrize(
    ("title", "url", "shown"),
    [
        (
            "Microsoft Word - IN013RIS E.doc",
            "https://rsis.ramsar.org/RISapp/files/RISrep/IN1208RIS.pdf",
            "Ramsar Information Sheet, East Calcutta Wetlands",
        ),
        (
            "Tank cascade system – Wikipedia",
            "https://en.wikipedia.org/wiki/Tank_cascade_system",
            "Tank cascade system (Wikipedia)",
        ),
        ("Kuttanad (Wikipedia)", "https://en.wikipedia.org/wiki/Kuttanad", "Kuttanad (Wikipedia)"),
        (
            "পূর্ব কলকাতা জলাভূমি",
            "https://bn.wikipedia.org/w/index.php?oldid=7939981",
            "East Kolkata Wetlands (Bengali Wikipedia)",
        ),
        ("Kolkata/East", "https://en.wikivoyage.org/w/index.php?title=Kolkata/East", "Kolkata/East (Wikivoyage)"),
        ("UCL Bartlett Kolkata report", "https://www.ucl.ac.uk/report.pdf", "UCL Bartlett Kolkata report"),
        (None, "https://example.org/a.pdf", "https://example.org/a.pdf"),
    ],
)
def test_source_titles_read_as_titles(title, url, shown):
    assert entries.source_title(title, url) == shown


def test_a_replaced_link_keeps_the_title_and_points_readers_at_the_new_address(con, imported, monkeypatch):
    url = con.execute("SELECT url FROM sources WHERE url LIKE '%oldid=1391778436'").fetchone()[0]
    names = {**config.source_titles(), "titles": {url: "Read here"}, "links": {url: "https://a.org/copy"}}
    monkeypatch.setattr(config, "source_titles", lambda: names)
    text, claims = entries.build(con, "kuttanad", date(2026, 12, 17))
    assert '[^1]: Read here: "' in text and "<https://a.org/copy>" in text and url not in text
    assert claims["citations"][0]["claims"][0]["source"]["url"] == "https://a.org/copy"


def test_a_republished_entry_keeps_its_first_publish_date(con, imported, tmp_path):
    con.execute("UPDATE entries SET status = 'published' WHERE slug = 'kuttanad'")
    digest = entries.content_hash(gold.entry_path("kuttanad").read_text())
    con.execute("UPDATE entries SET content_hash = ?, approved_hash = ? WHERE slug = 'kuttanad'", [digest, digest])
    for day in (17, 26):
        entries.publish(con, "kuttanad", out=tmp_path, wayback=False, push=False, today=date(2026, 12, day))
    page = (tmp_path / "site/src/content/stories/kuttanad.md").read_text()
    assert "published: '2026-12-17'" in page and "last_verified: '2026-12-26'" in page
