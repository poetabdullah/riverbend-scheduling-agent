"""is_explicit_affirmation (R-31, R-106): a deliberately conservative gate."""

import pytest

from riverbend.domain.affirmation import is_explicit_affirmation

ACCEPTED = [
    "yes", "Yes", "YES!", "yes.", "  yes  ", "yeah", "Yep", "correct", "Correct.", "confirm",
    "that's right", "That\u2019s right", "go ahead", "Go ahead!", "sure", "Sure.", "ok", "OK",
    "please do", "yes please do", "yes, go ahead", "ok sure", "yes yes", "yep, that's right",
    "okay", "Okay.", "OKAY", "alright", "Alright.", "all right", "All right.", "okay sure",
    "please go ahead", "Please go ahead.", "yes, please go ahead", "yes please go ahead",
    "right", "Right.", "yes, please.", "Yes go ahead.", "yeah", "Yeah.", "Yep.", "Sure.",
    # other ways a recogniser may write a yes, and combinations of the above
    "Okay\u2026", "Okay - go ahead", "Okay \u2014 go ahead", "Yes \u2014 please",
    "\u201cOkay.\u201d",
    "O.K.", "okay, thanks", "okay thank you", "yes, right", "okay, right", "Right, yes.",
    "Right, thanks.", "right right", "Right, go ahead.", "yes, do it", "okay do it",
]  # fmt: skip
REJECTED = [
    "", "   ", "no", "nope", "yes but", "yes, but make it earlier", "yes actually no",
    "wait", "hold on", "not yet", "don't", "dont", "yes change it", "instead", "maybe",
    "different time", "yes, but tuesday instead", "yes at 3pm", "yes 10:30", "yes tomorrow",
    "yes on friday", "ok next week", "yes, january 5", "yes?", "ok?", "sure?", "I guess",
    "yes please cancel", "hello", "sounds good", "that is right", "yes and also", "ye",
    "affirmative", "y", "yes no", "no yes", "stop", "yes however", "yes unless it rains",
    "um", "Um.", "uh-huh", "mm-hmm", "mmhmm", "uh huh", "hmm", "please", "please cancel it",
    "right now", "right?", "right then", "that is all right then", "alright then", "okay but",
    "okay at 3pm", "okay next week", "okay maybe", "please go ahead and change it",
    # a verb that is also a word of the allow-list, and dangling or cut-off words (review of A-38)
    "please correct that", "please correct it", "please correct me", "correct it", "correct that",
    "please confirm", "alright, for", "okay do", "okay, that", "okay you", "ok for now",
    "yes for now", "yes now", "right then", "right away", "all right then",
]  # fmt: skip


@pytest.mark.parametrize("text", ACCEPTED)
def test_accepts_only_short_explicit_affirmations(text: str) -> None:
    assert is_explicit_affirmation(text)


@pytest.mark.parametrize("text", REJECTED)
def test_rejects_negations_hedges_changes_new_times_and_unknown_text(text: str) -> None:
    assert not is_explicit_affirmation(text)


def test_there_are_at_least_thirty_cases() -> None:
    assert len(ACCEPTED) + len(REJECTED) >= 30


ACCEPTED_RESTATING = [
    ("Yes, please cancel it.", "cancellation"),
    ("yes cancel it", "cancellation"),
    ("Yeah, go ahead, cancel it", "cancellation"),
    ("yes book it", "booking"),
    ("Yes, please book that", "booking"),
    ("ok reschedule it", "reschedule"),
    ("yes please move it", "reschedule"),
    ("yes confirm it", "confirmation"),
    ("yes thank you", "booking"),
    ("sure thanks", None),
    ("yes do it", "cancellation"),
    ("yes, that's right, thanks", "booking"),
]
REJECTED_RESTATING = [
    ("yes please book it", "cancellation"),  # the wrong action
    ("yes cancel it", "booking"),
    ("yes cancel it", None),  # no action to match
    ("cancel it", "cancellation"),  # no yes at all
    ("please cancel it", "cancellation"),
    ("yes please cancel my other appointment too", "cancellation"),
    ("yes please cancel it and book another", "cancellation"),
    ("yes cancel it tomorrow", "cancellation"),
    ("yes please cancel it now for me thanks you", "cancellation"),  # too long to be a restatement
    ("yes but cancel it", "cancellation"),
    ("yes, cancel it?", "cancellation"),
    # a yes that smuggles in a change, a new time, or a different appointment
    ("yes please cancel it but move it instead", "cancellation"),
    ("yes cancel, actually wait", "cancellation"),
    ("yes book it for 3pm", "booking"),
    ("yes, cancel the other one", "cancellation"),
]


@pytest.mark.parametrize(("text", "action"), ACCEPTED_RESTATING)
def test_a_clear_yes_may_restate_the_action_being_confirmed(text: str, action: str | None) -> None:
    assert is_explicit_affirmation(text, action)


@pytest.mark.parametrize(("text", "action"), REJECTED_RESTATING)
def test_a_restatement_must_match_the_action_and_stay_short(text: str, action: str | None) -> None:
    assert not is_explicit_affirmation(text, action)
