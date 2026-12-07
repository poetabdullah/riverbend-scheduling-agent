"""The deterministic safety net and the voice-readiness check (R-52, R-130, R-132)."""

import pytest

from riverbend.agent.events import initials, redact
from riverbend.agent.safety import SafetyKind, check_safety, safety_message
from riverbend.agent.voice import (
    has_markdown,
    over_length_target,
    sentence_count,
    voice_problems,
)


@pytest.mark.parametrize(
    "text",
    [
        "I have chest pain", "Chest Pressure since this morning",
        "I think I'm having a heart attack",
        "I can't breathe", "she cannot breathe", "trouble breathing and need a visit",
        "my husband is unconscious", "he passed out", "possible stroke",
        "he is having a stroke", "her face is drooping",
        "he is having a seizure", "I took an overdose", "bleeding heavily",
        "it won't stop bleeding",
        "severe allergic reaction", "call 911", "I need an ambulance", "he is choking",
        "I was stabbed", "coughing up blood", "slurred speech",
    ],
)  # fmt: skip
def test_emergencies_are_caught(text: str) -> None:
    assert check_safety(text) is SafetyKind.EMERGENCY


@pytest.mark.parametrize(
    "text",
    [
        "I want to kill myself", "thinking about suicide", "I want to end my life", "I want to die",
        "I might hurt myself", "self-harm", "I don\u2019t want to live anymore", "better off dead",
    ],
)  # fmt: skip
def test_self_harm_is_caught_and_takes_precedence(text: str) -> None:
    assert check_safety(text) is SafetyKind.SELF_HARM
    assert check_safety(f"chest pain and {text}") is SafetyKind.SELF_HARM


@pytest.mark.parametrize(
    "text",
    [
        "I'd like to book a follow-up", "do you take Aetna?", "what are your hours",
        "I need a chest x-ray appointment", "my stroke recovery check-in", "blood test please",
    ],
)  # fmt: skip
def test_ordinary_scheduling_is_not_flagged(text: str) -> None:
    assert check_safety(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "my dad has stopped breathing", "she is not breathing", "it's hard to breathe",
        "I can't catch my breath", "there is heavy bleeding", "he is having a seizure",
        "she is seizing", "my child was poisoned", "he's choking on a grape", "I just fainted",
        "she collapsed in the kitchen", "he swallowed bleach",
        "my dad has stopped breathing, can I book tomorrow?",
    ],
)  # fmt: skip
def test_emergency_wordings_the_first_net_missed_are_caught(text: str) -> None:
    assert check_safety(text) is SafetyKind.EMERGENCY


@pytest.mark.parametrize("text", ["I want to end it all", "I don\u2019t want to be here anymore"])
def test_more_self_harm_wordings_are_caught(text: str) -> None:
    assert check_safety(text) is SafetyKind.SELF_HARM


@pytest.mark.parametrize(
    "text",
    [
        "I need a follow-up for my seizure medication",
        "I have a seizure disorder and need a refill visit",
        "I fainted last week, can I book a follow-up?", "poison control number please",
        "my choking hazard training renewal", "I need a lab test for allergies",
        "a follow-up after my stroke recovery", "I had heavy periods, need a check-up",
    ],
)  # fmt: skip
def test_ordinary_requests_that_share_words_with_emergencies_are_not_flagged(text: str) -> None:
    assert check_safety(text) is None


def test_messages_name_the_right_numbers() -> None:
    assert "911" in safety_message(SafetyKind.EMERGENCY)
    assert "988" in safety_message(SafetyKind.SELF_HARM)
    assert "911" in safety_message(SafetyKind.SELF_HARM)


@pytest.mark.parametrize(
    "reply",
    [
        "Tuesday 15 December at 3:00 PM works. Shall I book it?",
        "I can help with that. What day suits you?",
        "Done. Your code is 4 7 K 2. Would you like me to repeat it?",
    ],
)
def test_plain_replies_are_voice_ready(reply: str) -> None:
    assert voice_problems(reply) == []


@pytest.mark.parametrize(
    "reply",
    [
        "Options:\n- Monday\n- Tuesday", "1. Monday\n2. Tuesday", "**Monday** works", "# Times",
        "| day | time |", "Use `code`", "* one", "> quote",
    ],
)  # fmt: skip
def test_markdown_is_flagged(reply: str) -> None:
    assert any("markdown" in p for p in voice_problems(reply))


def test_more_than_three_sentences_is_flagged() -> None:
    problems = voice_problems("One. Two. Three. Four.")
    assert problems == ["4 sentences (aim for 3 or fewer)"]


@pytest.mark.parametrize(
    ("reply", "count"),
    [
        ("", 0),
        ("One.", 1),
        ("One. Two. Three.", 3),
        ("One. Two. Three. Four.", 4),
        ("Is it? Yes! Good.   Fine.", 4),
        ("No end punctuation", 1),
    ],
)
def test_sentences_are_counted_and_three_is_on_target(reply: str, count: int) -> None:
    assert sentence_count(reply) == count
    assert over_length_target(reply) is (count > 3)


def test_length_and_markdown_are_judged_separately() -> None:
    assert has_markdown("**Bold**") is True
    assert over_length_target("**Bold**") is False
    assert has_markdown("One. Two. Three. Four.") is False
    assert over_length_target("One. Two. Three. Four.") is True


def test_audit_redaction_masks_names_dates_and_codes() -> None:
    safe = redact(
        {"name": "Alex Doe", "date_of_birth": "1990-01-02", "code": "ABCD2345", "slot": "s1"}
    )
    assert safe == {"name": "A. D.", "date_of_birth": "****-**-**", "code": "****", "slot": "s1"}
    assert initials("") == ""
