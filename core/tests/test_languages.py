import pytest

from arai.voice.languages import is_bisaya, is_philippine
from arai.voice.numbers import in_words


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("unsay naa sa akong screen", True),
        ("asa ang akong bag", True),
        ("ano ang nasa screen ko", False),
        ("gusto ko kumain", False),
        ("human error is common", False),
    ],
)
def test_bisaya_is_told_from_filipino_and_english(text, expected):
    assert is_bisaya(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Sige.", True),
        ("Naka-schedule na ang meeting mo bukas ng umaga.", True),
        ("Wala nako makita ang file.", True),
        ("I found the file, and it may be old.", False),
        ("Yes.", False),
        ("42", False),
    ],
)
def test_which_sentences_are_read_as_filipino(text, expected):
    assert is_philippine(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Alas 3:45 PM na, sige.", "Alas three forty five P m na, sige."),
        ("Bukas ng 9:00 a.m. ang klase.", "Bukas ng nine a m ang klase."),
        ("May 3 kang gawain.", "May three kang gawain."),
        ("₱1,250.50 lang.", "one thousand two hundred fifty point five zero pesos lang."),
        ("Nasa 45% na, 31°C sa labas.", "Nasa forty five percent na, thirty one degrees sa labas."),
        ("Noong 1998 at 2026.", "Noong nineteen ninety eight at two thousand twenty six."),
        ("Tawagan mo ang 0917.", "Tawagan mo ang zero nine one seven."),
        ("Sa 12:05 at 1900.", "Sa twelve oh five at nineteen hundred."),
        ("Walang bilang dito.", "Walang bilang dito."),
    ],
)
def test_numbers_become_words(text, expected):
    assert in_words(text) == expected
