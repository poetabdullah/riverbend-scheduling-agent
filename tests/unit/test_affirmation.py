"""is_explicit_affirmation (R-31, R-106): a deliberately conservative gate."""

import pytest

from riverbend.domain.affirmation import is_explicit_affirmation

ACCEPTED = [
    "yes", "Yes", "YES!", "yes.", "  yes  ", "yeah", "Yep", "correct", "Correct.", "confirm",
    "that's right", "That\u2019s right", "go ahead", "Go ahead!", "sure", "Sure.", "ok", "OK",
    "please do", "yes please do", "yes, go ahead", "ok sure", "yes yes", "yep, that's right",
]  # fmt: skip
REJECTED = [
    "", "   ", "no", "nope", "yes but", "yes, but make it earlier", "yes actually no",
    "wait", "hold on", "not yet", "don't", "dont", "yes change it", "instead", "maybe",
    "different time", "yes, but tuesday instead", "yes at 3pm", "yes 10:30", "yes tomorrow",
    "yes on friday", "ok next week", "yes, january 5", "yes?", "ok?", "sure?", "I guess",
    "yes please cancel", "hello", "sounds good", "that is right", "yes and also", "ye",
    "okay", "affirmative", "y", "yes no", "no yes", "stop", "yes however", "yes unless it rains",
]  # fmt: skip


@pytest.mark.parametrize("text", ACCEPTED)
def test_accepts_only_short_explicit_affirmations(text: str) -> None:
    assert is_explicit_affirmation(text)


@pytest.mark.parametrize("text", REJECTED)
def test_rejects_negations_hedges_changes_new_times_and_unknown_text(text: str) -> None:
    assert not is_explicit_affirmation(text)


def test_there_are_at_least_thirty_cases() -> None:
    assert len(ACCEPTED) + len(REJECTED) >= 30
