"""Reading which of several appointments a patient's message names (R-22)."""

from __future__ import annotations

import pytest

from riverbend.agent.choice import normalise, resolve_choice, type_cue
from riverbend.agent.state import AppointmentRef


def ref(handle: str, start: str, type_name: str = "Follow-up Visit") -> AppointmentRef:
    return AppointmentRef(handle, f"id-{handle}", type_name, "described", "booked", start)


TUESDAY = ref("a1", "2026-12-15T09:00:00-07:00")  # a follow-up
WEDNESDAY = ref("a2", "2026-12-16T10:00:00-07:00", "Annual Physical")
FRIDAY = ref("a3", "2026-12-18T14:00:00-07:00")  # a second follow-up
THREE = [TUESDAY, WEDNESDAY, FRIDAY]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # a weekday
        ("the tuesday one", "a1"),
        ("Wednesday", "a2"),
        ("TUESDAY!!", "a1"),
        # a date, written the ways people write it
        ("the 16th", "a2"),
        ("16 December", "a2"),
        ("december 16th", "a2"),
        ("December 16", "a2"),
        ("16 December 2026", "a2"),
        ("the 15th please", "a1"),
        ("the 6th", None),  # not the 16th
        ("16 December 2025", None),  # another year
        ("I was born on 16 December 1985", None),  # a date of birth is not an appointment
        # a type
        ("the annual physical", "a2"),
        ("my physical", None),  # not the type's name: ask
        ("the follow-up", None),  # two follow-ups
        ("the follow up on tuesday", "a1"),  # the type and the weekday agree
        ("the follow-up on wednesday", None),  # they disagree
        # an ordinal, in the order they were listed
        ("the first one", "a1"),
        ("the second one", "a2"),
        ("the third one", "a3"),
        ("the second appointment", "a2"),
        ("the last one", "a3"),
        ("the latest one", "a3"),
        ("the 2nd", None),  # a day of the month, and nothing is on the 2nd
        ("the third", None),  # an ordinal alone is not a choice
        ("my last name is Lee", None),
        ("the first available slot", None),
        ("give me a second", None),
        # more than one, or none
        ("the first and the second", None),
        ("tuesday or wednesday", None),
        ("both of them", None),
        ("cancel it", None),
        ("yes", None),
        ("", None),
        # a known limit: a weekday used for the new time still names an appointment on that day;
        # the read-back and the patient's yes are what catch it
        ("move it to friday", "a3"),
    ],
)
def test_a_message_names_an_appointment_only_if_it_points_to_exactly_one(
    text: str, expected: str | None
) -> None:
    assert resolve_choice(text, THREE) == expected


def test_an_ordinal_past_the_end_names_nothing() -> None:
    assert resolve_choice("the third one", [TUESDAY, WEDNESDAY]) is None
    assert resolve_choice("the last one", [TUESDAY, WEDNESDAY]) == "a2"


def test_the_first_one_is_the_earliest_whatever_order_they_were_listed_in() -> None:
    later, earlier = ref("a1", "2026-12-18T14:00:00-07:00"), ref("a2", "2026-12-15T09:00:00-07:00")
    assert resolve_choice("the first one", [later, earlier]) == "a2"
    assert resolve_choice("the last one", [later, earlier]) == "a1"


def test_a_day_is_not_taken_for_a_longer_one_that_starts_with_it() -> None:
    first, sixteenth = (
        ref("a1", "2026-12-01T09:00:00-07:00"),
        ref("a2", "2026-12-16T09:00:00-07:00"),
    )
    both = [first, sixteenth]
    assert resolve_choice("december 16th", both) == "a2"
    assert resolve_choice("december 16", both) == "a2"
    assert resolve_choice("december 1", both) == "a1"
    assert resolve_choice("the 1st", both) == "a1"
    assert resolve_choice("the 16th of December", both) == "a2"


@pytest.mark.parametrize(
    "text",
    [
        "I was born on March 16th 1985",
        "born 16th March 1985",
        "I'm free on March 16th",  # another month: not the 16th of December
        "my birthday is the 16th of March",
    ],
)
def test_a_day_with_another_month_or_year_is_not_an_appointment_date(text: str) -> None:
    assert resolve_choice(text, [ref("a1", "2026-12-15T09:00:00-07:00"), WEDNESDAY]) is None


def test_the_longer_type_name_wins_over_one_inside_it() -> None:
    plain = ref("a1", "2026-12-15T09:00:00-07:00", "Physical")
    sports = ref("a2", "2026-12-16T09:00:00-07:00", "Sports Physical")
    assert resolve_choice("the sports physical", [plain, sports]) == "a2"
    assert resolve_choice("the physical", [plain, sports]) == "a1"


def test_an_appointment_must_have_a_start() -> None:
    with pytest.raises(TypeError):
        AppointmentRef("a1", "id", "Follow-up Visit", "described", "booked")  # type: ignore[call-arg]  # the test is that start is required


@pytest.mark.parametrize(
    ("name", "cue"),
    [
        ("Follow-up Visit", "follow up"),
        ("Lab Work", "lab"),
        ("Annual Physical", "annual physical"),
        ("New Patient Visit", "new patient"),
        ("Visit", "visit"),  # a lone generic word is kept
    ],
)
def test_the_words_a_patient_uses_for_a_type(name: str, cue: str) -> None:
    assert type_cue(name) == cue


def test_normalise_ignores_case_hyphens_and_punctuation() -> None:
    assert normalise("  The Follow-up, on TUESDAY!  ") == "the follow up on tuesday"
