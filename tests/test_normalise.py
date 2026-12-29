import pytest

from app.normalise import normalise, normalise_case, query_terms


def test_order_does_not_matter():
    assert normalise("white billu") == normalise("billu white")


def test_hindi_colour_maps_to_english():
    assert normalise("safed cat") == "cat white"


def test_hindi_animal_maps_to_english():
    assert normalise("safed billi") == "cat white"


def test_case_description_matches_a_query_in_other_words():
    stored = normalise_case("Billu", "white, answers to his name", "cat")
    # A searcher typing "safed cat" must find this case.
    for term in query_terms("safed cat"):
        assert term in stored.split()


def test_same_case_written_two_ways_gives_same_value():
    a = normalise_case("Billu", "white", "cat")
    b = normalise_case("Billu", "safed", "billi")
    assert a == b


def test_punctuation_and_case_are_ignored():
    assert normalise("WHITE, Billu!!") == "billu white"


def test_empty_text_gives_empty_value():
    assert normalise("") == ""


def test_devanagari_words_are_kept_and_danda_marks_are_separators():
    assert normalise("नमस्ते। मित्र॥") == "नमस्ते मित्र"


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        ("kaali", "black"),
        ("safeed", "white"),
        ("billee", "cat"),
        ("manjar", "cat"),
        ("kutra", "dog"),
        ("pandhra", "white"),
        ("बिल्ली", "cat"),
        ("कुत्ता", "dog"),
        ("सफेद", "white"),
        ("काली", "black"),
        ("मांजर", "cat"),
        ("पांढरा", "white"),
        ("कुत्रा", "dog"),
    ],
)
def test_additional_hindi_and_marathi_synonyms_are_mapped(word, expected):
    assert normalise(word) == expected


def test_kali_and_hari_are_not_mapped_as_colours():
    assert normalise("kali hari") == "hari kali"


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        ("kutri", "dog"),
        ("pandhri", "white"),
    ],
)
def test_mumbaikar_slang_is_mapped(word, expected):
    assert normalise(word) == expected
