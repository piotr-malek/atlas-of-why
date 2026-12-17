from atlas import quotes

SOURCE = (
    "Kuttanad is a region in Kerala.  It lies 0.6 to 2.2 metres below mean sea level, and farmers have\n"
    "cultivated rice there since the 1860s — on land reclaimed from Vembanad Lake. “Kayal” fields were "
    "made between 1912 and 1940."
)


def test_exact_match_returns_the_sources_own_text():
    m = quotes.find("it lies 0.6 to 2.2 metres below mean sea level", SOURCE, 95)
    assert m.ok and m.reason == "exact"
    assert m.span == "It lies 0.6 to 2.2 metres below mean sea level"


def test_normalisation_covers_quotes_dashes_case_and_whitespace():
    m = quotes.find('since the 1860s - on land reclaimed from vembanad lake. "kayal" fields', SOURCE, 95)
    assert m.ok and m.reason == "exact"
    assert m.span.startswith("since the 1860s —") and m.span.endswith("“Kayal” fields")


def test_a_small_wording_slip_passes_fuzzy_when_numbers_hold():
    m = quotes.find("Kayal fields were made between 1912 and 1940", SOURCE, 95)
    assert m.ok
    assert "1912 and 1940" in m.span


def test_a_changed_number_is_rejected_even_when_the_rest_matches():
    m = quotes.find("“Kayal” fields were made between 1912 and 1950.", SOURCE, 90)
    assert not m.ok
    assert "1950" in m.reason


def test_an_invented_quote_is_rejected():
    assert not quotes.find("The region is famous for its snake boat races held every August", SOURCE, 95).ok


def test_a_tiny_quote_is_rejected():
    assert not quotes.find("Kerala", SOURCE, 95).ok


def test_widen_prepends_the_sentences_that_name_what_the_quote_leaves_out():
    source = (
        "Kerala has many lakes.\n\nAbhaya Wewa is a reservoir built by King Pandukabhaya. "
        "It was constructed in 380 BC. The dam of the reservoir is 10 m high."
    )
    span = "The dam of the reservoir is 10 m high."
    assert quotes.widen(source, span, "The dam of Abhaya Wewa is 10 m high.", 1) == span
    assert quotes.widen(source, span, "The dam of Abhaya Wewa is 10 m high.", 2) == (
        "Abhaya Wewa is a reservoir built by King Pandukabhaya. It was constructed in 380 BC. " + span
    )
    assert quotes.widen(source, span, "The dam of the reservoir is 10 m high.", 2) == span
    assert quotes.widen(source, "Abhaya Wewa is a reservoir", "Kerala's Abhaya Wewa is a reservoir", 2) == (
        "Abhaya Wewa is a reservoir"
    )
