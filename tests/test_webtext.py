from atlas import webtext


def test_clean_drops_inline_tags_and_legacy_font_paragraphs():
    text = (
        "Reclamation began in the late 19<sup>th</sup> century.\n\n"
        "h¢-·¤-j-q¤- ̈t c¡-t¡-x® j¤-¶-c¡-t®. ay¢ ©d¡- l¤-j-i¤« oø-\n\n"
        "The bund was built in 1975, at 2° below the old bank."
    )
    assert webtext.clean(text) == (
        "Reclamation began in the late 19th century.\n\nThe bund was built in 1975, at 2° below the old bank."
    )


def test_garbled_spares_real_text_with_a_few_symbols():
    assert not webtext.garbled("Rainfall is 2,900 mm ± 300 mm; temperature 28 °C; ½ of the fields flood.")
    assert not webtext.garbled("കുട്ടനാട് സമുദ്രനിരപ്പിനുതാഴെയുള്ള പ്രദേശമാണ്")


def test_whole_joins_split_surrogates_and_replaces_lone_ones():
    text = webtext.whole("x \ud835\udc65 y \ud835 z")
    assert text == "x \U0001d465 y \ufffd z"
    text.encode("utf-8")
