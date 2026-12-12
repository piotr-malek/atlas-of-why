import pytest

from atlas import config


def test_config_has_no_problems():
    assert config.check() == []


def test_forces_cover_every_layer():
    assert {f.layer for f in config.forces()} == {"land_water", "people", "change"}


def test_season_1_has_its_seven_systems():
    s01 = config.season("s01")
    assert s01.half == "indian_ocean"
    assert [s.id for s in s01.systems] == [
        "indus",
        "ganges_brahmaputra",
        "kerala_backwaters",
        "sri_lanka_tanks",
        "maldives_atolls",
        "irrawaddy_salween",
        "andaman_coast",
    ]


def test_bot_wikis_are_not_used_as_local_languages():
    bots = set(config.scope().bot_wikis)
    assert not any(bots & set(c.wikis) for c in config.scope().countries)


@pytest.mark.parametrize(
    ("host", "family"),
    [
        ("en.wikipedia.org", "wikipedia"),
        ("ml.wikipedia.org", "wikipedia"),
        ("www.kerala.gov.in", "official"),
        ("rsis.ramsar.org", "official"),
        ("link.springer.com", "scholarly"),
        ("www.thehindu.com", "press"),
        ("www.keralatourism.org", "travel"),
        ("incredibleindia.gov.in", "travel"),
        ("example.com", "other"),
    ],
)
def test_family_of(host, family):
    assert config.source_families().family_of(host)[0] == family


def test_scoring_weights_sum_to_one():
    s = config.settings()["scoring"]
    assert sum(s["base"].values()) == pytest.approx(1.0)
    assert s["season"]["base_score"] + s["season"]["season_fit"] + s["season"]["visibility_pct"] == pytest.approx(1.0)
    q = s["question"]
    assert q["season_score"] + q["positivity"] + q["est_depth"] + q["novelty"] == pytest.approx(1.0)


def test_points_have_unique_ids_and_stable_hashes():
    points = config.points()
    assert len({p.id for p in points}) == len(points)
    assert all(p.content_hash() == p.content_hash() for p in points)
    assert {p.id for p in points} >= {"salt-lake", "kuttanad", "sri-lanka-tanks"}
