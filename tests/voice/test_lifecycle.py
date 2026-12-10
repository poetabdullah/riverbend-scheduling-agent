"""When a turn is a goodbye, abuse or an emergency, and the fixed lines that answer them
(A-39, A-44; R-176, R-177; rows CL-02, CL-09, CL-19, CL-24, CL-45 to CL-47, CL-53)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from riverbend.voice import lifecycle
from riverbend.voice.interruptions import FIXED_LINES as INTERRUPTION_LINES
from riverbend.voice.lifecycle import (
    FIXED_LINES,
    Utterance,
    classify,
    is_abusive,
    is_closing_phrase,
)
from riverbend.voice.rendering import render_for_speech
from riverbend.voice.speech import sentences


@pytest.mark.parametrize(
    "text",
    [
        "bye",
        "Bye.",
        "Goodbye!",
        "good bye",
        "bye bye",
        "that's all",
        "That\u2019s all.",  # the curly apostrophe a recogniser may write
        "that will be all",
        "no, that's all",
        "I'm done",
        "I am done.",
        "we're done",
        "hang up",
        "drop the call",
        "end the call",
        "okay, bye",
        "thanks, that's all",
        "thank you, goodbye",
        "bye now",
        "bye for now",
        "yeah that's all thanks",
        "alright bye",
        "GOODBYE!!!",
        "Ok, bye.",
        "good-bye",
    ],
)
def test_a_whole_utterance_that_is_only_a_goodbye_is_a_closing_phrase(text: str) -> None:
    assert is_closing_phrase(text)
    assert classify(text) is Utterance.CLOSING


@pytest.mark.parametrize(
    "text",
    [
        "no",
        "no thanks",
        "No, thank you.",  # may answer a question that is still open (A-39)
        "yes",
        "okay",
        "thanks",
        "I'm done with Monday, what about Tuesday",
        "that's all the slots you have on Tuesday?",
        "by the way, what are your hours",
        "bye the way",
        "by the way, bye is not in my plan",
        "goodbye to the old plan, I'd like a new patient visit",
        "can you hang up on my old appointment",
        "end the call after you cancel it",
        "",
    ],
)
def test_a_longer_request_or_a_bare_no_is_not_a_closing_phrase(text: str) -> None:
    assert not is_closing_phrase(text)
    assert classify(text) is Utterance.ORDINARY


@pytest.mark.parametrize(
    "text",
    [
        "fuck you",
        "Fuck off!",
        "screw you",
        "go to hell",
        "shut up",
        "shut the fuck up",
        "you asshole",
        "you piece of shit",
        "you stupid bot",
        "you're useless",
        "you are such a fucking idiot",
        "youre so dumb",
        "stupid robot",
        "useless assistant",
        "fucking robot",
        "I said shut up, you bitch",
    ],
)
def test_language_aimed_at_the_assistant_is_abuse(text: str) -> None:
    assert is_abusive(text)
    assert classify(text) is Utterance.ABUSE


@pytest.mark.parametrize(
    "text",
    [
        "I'm such an idiot, I gave the wrong date",
        "I am so stupid",
        "my insurance is useless",
        "this whole thing is stupid",
        "the old system was garbage",
        "oh shit, wrong date",
        "damn, that's the wrong day",
        "Dick Whitman, born in 1980",
        "my son Dick needs a visit",
        "what class is it",
        "the assistant said Monday",
        "I'm from Scunthorpe",
        "That was a stupid thing to do, I booked the wrong day",
        "can you dumb it down for me",
        "you dumb",  # could be "can you dumb it down", so only "you are dumb" counts
        "my stupid computer died",
        "the stupid thing is I forgot my code",
        "this useless system keeps timing out",
        "I told the dog to shut up",
    ],
)
def test_a_rude_word_that_is_not_aimed_at_the_assistant_is_not_abuse(text: str) -> None:
    assert not is_abusive(text)
    assert classify(text) is Utterance.ORDINARY


@pytest.mark.parametrize(
    "text",
    [
        "I can't breathe, bye",
        "I have chest pain, that's all",
        "I want to kill myself, shut up",
        "I am having a heart attack you stupid bot",
    ],
)
def test_an_emergency_wins_over_a_goodbye_or_abuse_in_the_same_utterance(text: str) -> None:
    assert classify(text) is Utterance.EMERGENCY


def test_every_fixed_line_is_spoken_as_it_is_written_with_no_digit_and_no_odd_word() -> None:
    for line in (*FIXED_LINES, *INTERRUPTION_LINES):
        spoken = render_for_speech(line)
        assert not re.search(r"\d", spoken), line
        assert "  " not in spoken, line
        assert all(sentences(spoken)), line  # no empty sentence for the engine


def test_assumption_a44_lists_every_phrase_the_code_matches() -> None:
    """A-44 is the reasoning for the rule, so it must name what the rule is: a phrase added to the
    code and not to A-44 (or the reverse) fails here."""
    root = Path(__file__).resolve().parents[2]
    text = (root / "docs" / "ASSUMPTIONS.md").read_text(encoding="utf-8")
    row = next(line for line in text.splitlines() if line.startswith("| A-44 |"))
    written = lifecycle._words(row)
    for group in (
        lifecycle.CLOSING_PHRASES,
        lifecycle.SMALL_WORDS,
        lifecycle.ABUSE_PHRASES,
        lifecycle.INSULT_NOUNS,
        lifecycle.INSULT_ADJECTIVES,
        lifecycle.INSULT_ONLY_AFTER_ARE,
        lifecycle.AIMED_AT,
    ):
        for phrase in group:
            assert f" {phrase} " in f" {written} ", phrase
