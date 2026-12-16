from atlas import lint


def test_sentences_do_not_split_on_initials():
    text = "Chief Minister B. C. Roy began it in 1962. The lakes were filled."
    assert lint.sentences(text) == ["Chief Minister B. C. Roy began it in 1962.", "The lakes were filled."]
