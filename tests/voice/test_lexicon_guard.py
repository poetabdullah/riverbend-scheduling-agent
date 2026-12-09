"""The unknown-word guard (A-41, R-186): no word the lexicon lacks is left for the engine."""

from __future__ import annotations

from pathlib import Path

import pytest

from riverbend.voice.worker.lexicon import (
    RESPELLINGS,
    guard_unknown_words,
    load_lexicon,
    plain_letters,
    tidy,
)

LEXICON = frozenset(
    (
        "hello",
        "this",
        "is",
        "the",
        "river",
        "bend",
        "general",
        "hospital",
        "that",
        "is",
        "what",
        "who",
        "a",
        "b",
        "c",
        "d",
        "e",
        "f",
        "g",
        "h",
        "i",
        "j",
        "k",
        "l",
        "m",
        "n",
        "o",
        "p",
        "q",
        "r",
        "s",
        "t",
        "u",
        "v",
        "w",
        "x",
        "y",
        "z",
        "smith",
        "jordan",
        "neil",
        "it's",
        "i'm",
        "don't",
        "my",
        "one",
        "two",
        "three",
        "four",
        "five",
        "six",
        "seven",
        "eight",
        "nine",
        "zero",
        "please",
        "your",
        "name",
        "sierra",
        "golf",
        "mike",
        "as",
        "in",
        "right",
        "here",
    )
)


def guard(text: str) -> str:
    return guard_unknown_words(text, LEXICON.__contains__)


def test_words_the_lexicon_has_are_left_alone() -> None:
    assert guard("Hello, this is Jordan Smith.") == "Hello, this is Jordan Smith."


def test_a_contraction_the_lexicon_lacks_is_said_in_full() -> None:
    assert guard("That's right, what's your name?") == "that is right, what is your name?"


def test_a_missing_possessive_loses_only_the_s_sound() -> None:
    assert guard("Smith's name") == "smith name"


def test_a_clinic_name_uses_its_respelling() -> None:
    assert RESPELLINGS["riverbend"] == "river bend"
    assert guard("Riverbend General Hospital") == "river bend General Hospital"


def test_an_inflected_word_the_lexicon_lacks_is_said_as_its_base() -> None:
    for written, base in (
        ("openings", "opening"), ("details", "detail"), ("verified", "verify"),
        ("stopped", "stop"), ("making", "make"), ("quickly", "quick"), ("visits", "visit"),
        ("minutes", "minute"), ("families", "family"),
    ):  # fmt: skip
        known = LEXICON | {base}
        assert guard_unknown_words(written, known.__contains__) == base


def test_a_name_is_not_cut_into_two_small_words() -> None:
    known = LEXICON | {"ras", "hid"}
    assert guard_unknown_words("Rashid", known.__contains__) == "R A S H I D"


def test_an_unknown_compound_is_split_into_known_words() -> None:
    assert guard("riverhospital") == "river hospital"


def test_an_unknown_name_is_spelled_letter_by_letter_and_never_dropped() -> None:
    assert guard("Xiomara") == "X I O M A R A"
    assert guard("Nguyen") == "N G U Y E N"


def test_an_apostrophe_name_is_split_at_the_apostrophe() -> None:
    assert guard("O'Neil") == "o neil"


def test_the_curly_apostrophe_is_written_straight_because_the_lexicon_keys_on_that() -> None:
    assert guard("I\u2019m here") == "I'm here"


def test_a_digit_that_reaches_the_guard_is_said_digit_by_digit() -> None:
    assert guard("214") == "two one four"


def test_the_guard_leaves_ordinary_punctuation_alone() -> None:
    assert guard("Hello, one; two!") == "Hello, one; two!"


def test_brackets_slashes_and_stray_apostrophes_are_set_apart_from_words() -> None:
    assert guard("(Hello) smith/jordan") == "Hello smith jordan"
    assert guard("here' right") == "here right"


def test_letters_and_digits_run_together_are_said_apart() -> None:
    assert guard("a9e3") == "a nine e three"


def test_loading_a_lexicon_reads_the_first_word_of_each_line(tmp_path: Path) -> None:
    path = tmp_path / "lexicon.txt"
    path.write_text("Hello HH AH L OW\nriver R IH V ER\n", encoding="utf-8")
    assert load_lexicon(path) == frozenset({"hello", "river"})


def test_a_contraction_the_lexicon_lacks_is_expanded_not_cut_at_the_apostrophe() -> None:
    known = LEXICON | {"can", "will", "not", "you", "are", "would", "have"}
    for written, spoken in (
        ("can't", "can not"), ("won't", "will not"), ("you're", "you are"),
        ("i'd", "i would"), ("you've", "you have"), ("isn't", "is not"),
    ):  # fmt: skip
        assert guard_unknown_words(written, known.__contains__) == spoken


@pytest.mark.parametrize(
    ("written", "plain"),
    [("Jos\u00e9", "Jose"), ("Zo\u00eb", "Zoe"), ("\u00c5sa", "Asa"), ("\u0141ukasz", "Lukasz"),
     ("Stra\u00dfe", "Strasse"), ("Bj\u00f8rn", "Bjorn"), ("Fran\u00e7ois", "Francois")],
)  # fmt: skip
def test_an_accented_name_keeps_its_letters(written: str, plain: str) -> None:
    assert plain_letters(written) == plain
    assert tidy(written) == plain


def test_tidy_never_deletes_a_letter_or_digit_of_latin_text() -> None:
    text = "Jos\u00e9 O'Neil-Nguyen, room 4B at 9:30 (Health/Colorado) \u2014 Zo\u00eb"
    kept = [char for char in plain_letters(text) if char.isalnum()]
    assert [char for char in tidy(text) if char.isalnum()] == kept
