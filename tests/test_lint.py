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
