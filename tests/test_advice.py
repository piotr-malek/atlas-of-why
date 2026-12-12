import json
from datetime import datetime, timedelta
from pathlib import Path

from atlas import advice

PAGE = json.loads((Path(__file__).parents[1] / "spikes" / "results" / "a13_india.json").read_text())
NOW = datetime(2026, 12, 12, 9)


def stored(con, status, summary="Manipur\\nFCDO advises against all but essential travel.", when=NOW, country="IN"):
    item = advice.Advice(country, when, status, summary, "https://www.gov.uk/foreign-travel-advice/india")
    advice.store(con, item)
    return item


def test_parse_reads_status_and_the_named_areas():
    item = advice.parse("IN", PAGE, NOW, advice.PAGE + "india")
    assert item.level == "parts"
    assert "Manipur" in item.summary and "Jammu and Kashmir" in item.summary
    assert "<" not in item.summary


def test_levels():
    def level(status):
        return advice.Advice("X", NOW, status, "", "").level

    assert level([]) == "none"
    assert level(["avoid_all_but_essential_travel_to_parts"]) == "parts"
    assert level(["avoid_all_travel_to_parts", "avoid_all_travel_to_whole_country"]) == "whole_country"


def test_no_warnings_allow_everything(con):
    stored(con, [], "")
    assert advice.effect(con, "e", "IN", NOW).go_with_locals is True


def test_whole_country_blocks_without_a_decision(con):
    stored(con, ["avoid_all_travel_to_whole_country"])
    result = advice.effect(con, "e", "IN", NOW)
    assert (result.go_with_locals, result.travel_nudges) == (False, False)


def test_parts_need_a_decision_that_lapses_when_the_advice_changes(con):
    stored(con, ["avoid_all_travel_to_parts"])
    assert advice.effect(con, "e", "IN", NOW).go_with_locals is False
    advice.decide(con, "e", "IN", "ok", "Kerala is not named")
    assert advice.effect(con, "e", "IN", NOW).go_with_locals is True
    stored(con, ["avoid_all_travel_to_parts"], when=NOW + timedelta(days=7))
    assert advice.effect(con, "e", "IN", NOW + timedelta(days=7)).go_with_locals is True
    stored(con, ["avoid_all_travel_to_parts"], "Kerala\\nFCDO advises against all travel.", NOW + timedelta(days=14))
    changed = advice.effect(con, "e", "IN", NOW + timedelta(days=14))
    assert changed.go_with_locals is False and "changed" in changed.reason


def test_avoid_decision_blocks(con):
    stored(con, ["avoid_all_travel_to_parts"])
    advice.decide(con, "e", "IN", "avoid", "Manipur is named")
    assert advice.effect(con, "e", "IN", NOW).go_with_locals is False


def test_old_advice_is_stale(con):
    stored(con, [], "", when=NOW - timedelta(days=advice.STALE_DAYS + 1))
    assert advice.effect(con, "e", "IN", NOW).stale is True
