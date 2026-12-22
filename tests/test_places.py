from atlas import places

TEXT = """---
title: T
pin: {lat: 9.4, lon: 76.42}
notice:
- The Thanneermukkom barrier shuts in the dry months. [c:r001]
---
Boats leave Alappuzha at dawn. [c:r002] The fields of Kuttanad lie low. [c:r003]

## Questions readers ask

Is Kottayam far? [c:r004]
"""


def test_story_text_drops_markers_and_reader_questions_and_keeps_notice():
    text = places.story_text(TEXT)
    assert "[c:" not in text
    assert "Kottayam" not in text
    assert "Thanneermukkom barrier" in text


def test_in_text_keeps_only_names_spelled_as_in_the_story():
    names = [
        places.Named(name="Alappuzha", kind="town"),
        places.Named(name="the Thanneermukkom barrier", kind="barrier"),
        places.Named(name="Alleppey", kind="town"),
        places.Named(name="Kuttanad", kind="wetland"),
        places.Named(name="alappuzha", kind="town"),
    ]
    kept = places.in_text(names, places.story_text(TEXT), "Kuttanad")
    assert [n.name for n in kept] == ["Alappuzha", "Thanneermukkom barrier"]


def test_coords_reads_p625_and_km_measures_distance():
    entity = {"claims": {"P625": [{"mainsnak": {"datavalue": {"value": {"latitude": 9.5, "longitude": 76.3}}}}]}}
    assert places.coords(entity) == (9.5, 76.3)
    assert 16 < places.km(9.4, 76.42, 9.5, 76.3) < 18


def test_by_suffix_finds_named_tanks_and_barriers():
    found = places.by_suffix(
        "Kings built Abhaya Wewa first. The Thanneermukkom Barrier came later.", ["Wewa", "Barrier"]
    )
    assert [n.name for n in found] == ["Abhaya Wewa", "Thanneermukkom Barrier"]
