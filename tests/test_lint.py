from atlas import lint


def test_sentences_do_not_split_on_initials():
    text = "Chief Minister B. C. Roy began it in 1962. The lakes were filled."
    assert lint.sentences(text) == ["Chief Minister B. C. Roy began it in 1962.", "The lakes were filled."]


def test_a_marker_after_the_full_stop_ends_the_sentence():
    text = "The land sits low. [c:g1] Rivers flood it. [c:g2,g3] Why?"
    assert lint.sentences(text) == ["The land sits low. [c:g1]", "Rivers flood it. [c:g2,g3]", "Why?"]


def test_bare_group_markers_are_normalised():
    from atlas import draft

    text = "Low land. [g50, g59] Rain. [c:d.kuttanad.climate_annual_rain] Old [g7]."
    assert draft.normalise_markers(text) == "Low land. [c:g50,g59] Rain. [c:d.kuttanad.climate_annual_rain] Old [c:g7]."


def test_an_uncited_sentence_takes_the_next_marker_in_its_paragraph():
    from atlas import draft

    text = "Rivers slowed. Silt built it. [c:r6] Is it low? It floods. [c:r7,r8] No source says.\nNew para."
    want = "Rivers slowed. [c:r6] Silt built it. [c:r6] Is it low? It floods. [c:r7,r8] No source says.\nNew para."
    assert draft.carry_markers(text) == want


def test_a_dek_longer_than_the_site_allows_is_an_error():
    dek = " ".join(["word"] * 31)
    text = f"---\ntitle: Why is Kuttanad low?\ndek: {dek}\nnotice: [a, b, c]\n---\n\n## Opening\n\nLow. [c:r1]\n"
    assert any(p.where == "dek" for p in lint.lint(text, ["Kuttanad"], {"r1"}))


def shape(*headings: str) -> list[str]:
    body = "\n\n".join(f"## {h}\n\nLow land. [c:r1]" for h in headings)
    text = f"---\ntitle: Why is Kuttanad low?\ndek: Low.\nnotice: [a, b, c]\n---\n\n{body}\n"
    return [p.message for p in lint.lint(text, ["Kuttanad"], {"r1"}) if p.where == "sections"]


def test_a_story_has_an_opening_and_headings_of_its_own():
    assert shape("Opening", "A field in a lake", "Who empties it?", "The other water", "Questions readers ask") == []
    assert "names a category" in shape("Opening", "A field in a lake", "People", "The other water")[0]
    assert shape("Opening", "A field in a lake", "The other water")
    assert shape("Opening", "Same", "Same", "The other water")
    assert "must come last" in shape("Opening", "One", "Two", "Questions readers ask", "Three")[0]


def test_older_drafts_keep_the_four_fixed_sections():
    assert shape("Opening", "Land and water", "People", "Change", "Questions readers ask") == []


def test_the_story_sections_leave_out_reader_questions_and_note_text():
    assert lint.story_sections("## Opening\n\nA.\n\n## Why?\n\nB.\n\n## Questions readers ask\n\nC.") == [
        "Opening",
        "Why?",
    ]
    assert lint.story_sections("## Note\n\nA.") == []
