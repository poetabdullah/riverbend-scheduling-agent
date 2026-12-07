"""The deterministic safety net and the voice-readiness check (R-52, R-130, R-132)."""

import pytest

from riverbend.agent.events import initials, redact
from riverbend.agent.safety import SafetyKind, check_safety, safety_message
from riverbend.agent.voice import voice_problems


@pytest.mark.parametrize(
    "text",
    [
        "I have chest pain", "Chest Pressure since this morning",
        "I think I'm having a heart attack",
        "I can't breathe", "she cannot breathe", "trouble breathing and need a visit",
        "my husband is unconscious", "he passed out", "possible stroke",
        "he is having a stroke", "her face is drooping",
        "seizure", "I took an overdose", "bleeding heavily", "it won't stop bleeding",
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


def test_audit_redaction_masks_names_dates_and_codes() -> None:
    safe = redact(
        {"name": "Alex Doe", "date_of_birth": "1990-01-02", "code": "ABCD2345", "slot": "s1"}
    )
    assert safe == {"name": "A. D.", "date_of_birth": "****-**-**", "code": "****", "slot": "s1"}
    assert initials("") == ""
