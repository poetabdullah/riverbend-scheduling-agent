"""Rendering a reply for the ear (A-41, R-185, R-192): digits become words, codes are spelled."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from riverbend.domain.verification import (
    CODE_ALPHABET,
    new_confirmation_code,
    new_handoff_reference,
)
from riverbend.voice.rendering import (
    NATO,
    cardinal,
    clock,
    clock_24h,
    contains_code,
    digits,
    ordinal,
    render_for_speech,
    year_words,
)
from riverbend.voice.worker.phonemes import Phonemizer

SEED = json.loads((Path(__file__).resolve().parents[2] / "data" / "seed.json").read_text("utf-8"))


def strings(node: object) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [text for value in node.values() for text in strings(value)]
    if isinstance(node, list):
        return [text for value in node for text in strings(value)]
    return []


@pytest.mark.parametrize(
    ("number", "words"),
    [
        (0, "zero"), (7, "seven"), (12, "twelve"), (19, "nineteen"), (20, "twenty"),
        (21, "twenty one"), (99, "ninety nine"), (100, "one hundred"),
        (214, "two hundred fourteen"),
        (1000, "one thousand"), (1005, "one thousand five"), (80_000, "eighty thousand"),
        (999_999, "nine hundred ninety nine thousand nine hundred ninety nine"),
    ],
)  # fmt: skip
def test_cardinals(number: int, words: str) -> None:
    assert cardinal(number) == words


def test_cardinal_refuses_numbers_it_cannot_say() -> None:
    for bad in (-1, 1_000_000):
        with pytest.raises(ValueError, match="supports"):
            cardinal(bad)


@pytest.mark.parametrize(
    ("number", "words"),
    [(1, "first"), (2, "second"), (3, "third"), (4, "fourth"), (5, "fifth"), (8, "eighth"),
     (9, "ninth"), (12, "twelfth"), (13, "thirteenth"), (14, "fourteenth"), (20, "twentieth"),
     (21, "twenty first"), (22, "twenty second"), (30, "thirtieth"), (31, "thirty first")],
)  # fmt: skip
def test_ordinals(number: int, words: str) -> None:
    assert ordinal(number) == words


@pytest.mark.parametrize(
    ("year", "words"),
    [(1985, "nineteen eighty five"), (1905, "nineteen oh five"), (1900, "nineteen hundred"),
     (2000, "two thousand"), (2005, "two thousand five"), (2010, "twenty ten"),
     (2026, "twenty twenty six"), (2099, "twenty ninety nine")],
)  # fmt: skip
def test_years(year: int, words: str) -> None:
    assert year_words(year) == words


@pytest.mark.parametrize(
    ("hour", "minute", "meridiem", "words"),
    [(12, 0, "PM", "twelve noon"), (12, 0, "AM", "twelve midnight"),
     (8, 0, "AM", "eight o'clock in the morning"), (1, 5, "PM", "one oh five in the afternoon"),
     (12, 30, "PM", "twelve thirty in the afternoon"),
     (3, 45, "PM", "three forty five in the afternoon"),
     (5, 59, "PM", "five fifty nine in the afternoon"), (6, 0, "PM", "six o'clock in the evening"),
     (7, 15, "PM", "seven fifteen in the evening"), (12, 15, "AM", "twelve fifteen in the morning"),
     (17, 0, None, "five o'clock in the afternoon"), (19, 30, None, "seven thirty in the evening")],
)  # fmt: skip
def test_times_of_day(hour: int, minute: int, meridiem: str | None, words: str) -> None:
    spoken = clock_24h(hour, minute) if meridiem is None else clock(hour, minute, meridiem)
    assert spoken == words


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        # SP-01 times
        ("It is at 12:00 PM.", "It is at twelve noon."),
        (
            "Open 8:00 AM to 5:00 PM",
            "Open eight o'clock in the morning to five o'clock in the afternoon",
        ),
        ("at 9am", "at nine o'clock in the morning"),
        ("at 2:30 p.m and then", "at two thirty in the afternoon and then"),
        # SP-02 dates
        (
            "Monday 14 December at 1:00 PM",
            "Monday the fourteenth of December at one o'clock in the afternoon",
        ),
        ("on December 2nd", "on December second"),
        ("on 1 January", "on the first of January"),
        # SP-03 years
        ("born 12 March 1985", "born the twelfth of March nineteen eighty five"),
        ("in 2026", "in twenty twenty six"),
        # SP-04 phone numbers
        ("Call (303) 555-0142.", "Call three zero three, five five five, zero one four two."),
        ("Call 303-555-0142", "Call three zero three, five five five, zero one four two"),
        # SP-05 time zones
        ("12:00 PM MST", "twelve noon Mountain Time"),
        ("3:00 PM MDT", "three o'clock in the afternoon Mountain Time"),
        # numbers, ordinals, symbols
        ("Suite 210", "Suite two hundred ten"),
        ("exit 214 for 1.5 miles", "exit two hundred fourteen for one point five miles"),
        ("postal code 80000", "postal code eight zero zero zero zero"),
        ("the 4th floor", "the fourth floor"),
        ("$25 or 10%", "twenty five dollars or ten percent"),
        ("$7.50", "seven dollars and fifty cents"),
        ("1,200 visits", "one thousand two hundred visits"),
        ("Tom & Jerry", "Tom and Jerry"),
    ],
)
def test_structured_items_become_words(text: str, spoken: str) -> None:
    assert render_for_speech(text) == spoken


def test_a_sentence_without_numbers_is_unchanged() -> None:
    sentence = "Which one suits you best, or shall I look later in the week?"
    assert render_for_speech(sentence) == sentence


def test_no_digit_survives_rendering_of_any_seed_string() -> None:
    for text in strings(SEED):
        assert not re.search(r"\d", render_for_speech(text)), text


# --- codes (SP-06, R-192) ---------------------------------------------------------------------
def test_a_confirmation_code_is_spelled_with_the_phonetic_alphabet() -> None:
    assert render_for_speech("Your code is SGPMHB10.") == (
        "Your code is S as in Sierra, G as in Golf, P as in Papa, M as in Mike, "
        "then H as in Hotel, B as in Bravo, one, zero."
    )


def test_a_code_the_agent_already_spelled_out_is_spoken_the_same_way() -> None:
    assert render_for_speech("Your code is S, G, P, M, H, B, one, zero. Anything else?") == (
        "Your code is S as in Sierra, G as in Golf, P as in Papa, M as in Mike, "
        "then H as in Hotel, B as in Bravo, one, zero. Anything else?"
    )


def test_a_handoff_reference_is_spelled_including_its_prefix() -> None:
    assert render_for_speech("Your reference is HO-4K7X2M.") == (
        "Your reference is H as in Hotel, O as in Oscar, four, K as in Kilo, "
        "then seven, X as in X ray, two, M as in Mike."
    )


def test_a_plain_count_is_not_mistaken_for_a_code() -> None:
    assert (
        render_for_speech("one, two, three, four, five, six") == "one, two, three, four, five, six"
    )


def test_every_generated_code_and_reference_is_spelled_and_leaves_no_digit() -> None:
    for _ in range(300):
        for text in (new_confirmation_code(), new_handoff_reference()):
            spoken = render_for_speech(f"It is {text}.")
            assert not re.search(r"\d", spoken), text
            assert spoken.count(" as in ") == sum(1 for c in text if c.isalpha()), text


def test_the_phonetic_alphabet_covers_every_letter_of_the_code_alphabet() -> None:
    assert {c for c in CODE_ALPHABET if c.isalpha()} <= set(NATO)
    assert digits("0142") == "zero one four two"


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        # SP-01: the 24-hour clock, and times with no AM or PM
        ("Thursday 08:00 to 19:00",
         "Thursday eight o'clock in the morning to seven o'clock in the evening"),
        ("closes at 00:00", "closes at twelve midnight"),
        ("12:00", "twelve o'clock"),
        ("2:00", "two o'clock"),
        ("1:30", "one thirty"),
        ("between 2:00 and 4:00 PM", "between two o'clock and four o'clock in the afternoon"),
        ("13:00 PM", "one o'clock in the afternoon"),
        ("17:30", "five thirty in the afternoon"),
        ("12:00 AM", "twelve midnight"),
        ("12:30 PM", "twelve thirty in the afternoon"),
        ("12:15 AM", "twelve fifteen in the morning"),
        ("10:05 AM", "ten oh five in the morning"),
        ("11:59 PM", "eleven fifty nine in the evening"),
        ("6:00 PM", "six o'clock in the evening"),
        # SP-02, SP-03: dates and years, including the ends of the ranges
        ("the 31st", "the thirty first"),
        ("on the 1st", "on the first"),
        ("in 1900", "in nineteen hundred"),
        ("in 2000", "in two thousand"),
        ("in 2005", "in two thousand five"),
        ("2026-12-10", "December tenth, twenty twenty six"),
        ("2026-12-10T15:30:00-07:00",
         "December tenth, twenty twenty six at three thirty in the afternoon"),
        ("12/10/2026", "December tenth, twenty twenty six"),
        # SP-04: phone numbers in other shapes
        ("303.555.0142", "three zero three, five five five, zero one four two"),
        ("3035550142", "three zero three, five five five, zero one four two"),
        ("+1 303 555 0142", "one, three zero three, five five five, zero one four two"),
        ("555-0142", "five five five, zero one four two"),
        # numbers: a quantity written with a comma is a quantity, not a year or a code
        ("10,000 visits", "ten thousand visits"),
        ("1,950 patients", "one thousand nine hundred fifty patients"),
        ("999,999", "nine hundred ninety nine thousand nine hundred ninety nine"),
        ("1,000,000", "one zero zero zero zero zero zero"),
        ("$1,200.50", "one thousand two hundred dollars and fifty cents"),
        ("$2500000", "two five zero zero zero zero zero dollars"),
        ("1000000th", "one zero zero zero zero zero zero th"),
        # symbols that would otherwise be dropped
        ("<5 minutes", "less than five minutes"),
        ("15+ minutes", "fifteen plus minutes"),
        ("-5", "minus five"),
        ("#4", "number four"),
        # SP-06: codes in other places and shapes
        ("H, O, 4, K, 7, X, 2, M",
         "H as in Hotel, O as in Oscar, four, K as in Kilo, then seven, X as in X ray, "
         "two, M as in Mike"),
        ("Your code is S, G, P, M, H, B, one, zero, A reminder will follow", None),
        ("ABC, D, E, F, G, H", "ABC, D, E, F, G, H"),
    ],
)  # fmt: skip
def test_more_times_dates_numbers_symbols_and_codes(text: str, spoken: str | None) -> None:
    rendered = render_for_speech(text)
    if spoken is None:  # a code followed by prose: the code is spelled and the prose is left alone
        assert rendered.endswith("one, zero, A reminder will follow")
        assert "as in" in rendered
    else:
        assert rendered == spoken


def test_a_code_at_the_start_of_a_sentence_and_two_codes_in_one_reply() -> None:
    spoken = render_for_speech("SGPMHB10 is the first. HO-4K7X2M is the second.")
    assert spoken.count("S as in Sierra") == 1
    assert spoken.count("H as in Hotel") == 2
    assert not re.search(r"\d", spoken)


def sayable(text: str) -> Phonemizer:
    """A phonemizer for tests: every word is known, so only what the renderer leaves matters."""
    return Phonemizer({}, frozenset(chr(code) for code in range(0x20, 0x400)), lambda _word: "x")


def test_a_lower_case_code_is_not_taken_for_a_word_but_still_leaves_no_digit() -> None:
    rendered = render_for_speech("sgpmhb10")
    assert "as in" not in rendered
    assert not re.search(r"\d", "".join(sayable(rendered).chunks(rendered)))


def test_a_bare_time_with_a_leading_zero_is_the_24_hour_clock() -> None:
    assert clock_24h(8, 0) == "eight o'clock in the morning"
    assert clock(2, 0, "") == "two o'clock"


@given(st.text(max_size=80))
def test_rendering_never_raises_and_leaves_no_digit_for_the_speech_engine(text: str) -> None:
    rendered = render_for_speech(text)
    assert not re.search(r"\d", "".join(sayable(rendered).chunks(rendered))), (text, rendered)


@given(st.integers(min_value=0, max_value=10**15))
def test_any_whole_number_is_said_in_words_or_digit_by_digit(value: int) -> None:
    assert not re.search(r"\d", render_for_speech(str(value)))


@pytest.mark.parametrize("text", ["\u00b2", "x\u00b3", "\u0663\u0663", "\u2467", "\u00bd"])
def test_a_digit_in_another_form_is_said_and_never_crashes(text: str) -> None:
    rendered = render_for_speech(text)
    chunks = sayable(rendered).chunks(rendered)
    assert chunks
    assert not re.search(r"\d", "".join(chunks))
    assert digits("\u00b2\u0663") == "two three"


@pytest.mark.parametrize(
    "text",
    ["Your code is SGPMHB10.", "Your reference is HO-4K7X2M.",
     "Your code is S, G, P, M, H, B, one, zero.", "SGPMHB10 is it"],
)  # fmt: skip
def test_a_code_is_found_however_it_is_written(text: str) -> None:
    assert contains_code(text)


@pytest.mark.parametrize(
    "text", ["Monday 14 December at 12:00 PM.", "one, two, three, four, five, six", "Hello there."]
)
def test_ordinary_sentences_hold_no_code(text: str) -> None:
    assert not contains_code(text)


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("call 911 now", "call nine one one now"),
        ("call or text 988.", "call or text nine eight eight."),
        ("dial 911, or 988 for a crisis", "dial nine one one, or nine eight eight for a crisis"),
        ("a code of 9110", "a code of nine thousand one hundred ten"),
        ("1,911 visits", "one thousand nine hundred eleven visits"),
        ("911.5 miles", "nine hundred eleven point five miles"),
        ("98.8%", "ninety eight point eight percent"),
        ("room 911 on floor 9", "room nine one one on floor nine"),
        (
            "your reference is HO-1NY988.",
            "your reference is H as in Hotel, O as in Oscar, one, N as in November, "
            "then Y as in Yankee, nine, eight, eight.",
        ),
    ],
)
def test_the_emergency_and_crisis_numbers_are_said_digit_by_digit(text: str, spoken: str) -> None:
    assert render_for_speech(text) == spoken
