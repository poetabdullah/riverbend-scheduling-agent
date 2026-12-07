"""Relative date rules (R-124, A-21): the phrase is resolved by code against an injected today."""

from datetime import date, time

import pytest

from riverbend.agent.dates import When, WhenError, parse_when
from riverbend.domain.scheduling import PartOfDay

MONDAY = date(2026, 12, 7)
TUESDAY = date(2026, 12, 8)
FRIDAY = date(2026, 12, 11)
DEC_28 = date(2026, 12, 28)


def day(value: date) -> tuple[date, date]:
    return value, value


@pytest.mark.parametrize(
    ("today", "phrase", "expected"),
    [
        (MONDAY, "today", day(MONDAY)),
        (MONDAY, "tomorrow", day(date(2026, 12, 8))),
        (MONDAY, "Tuesday", day(date(2026, 12, 8))),
        (TUESDAY, "Tuesday", day(date(2026, 12, 15))),  # said on a Tuesday: a week out
        (TUESDAY, "this Tuesday", day(date(2026, 12, 15))),
        (TUESDAY, "next Tuesday", day(date(2026, 12, 15))),
        (MONDAY, "next Tuesday", day(date(2026, 12, 15))),  # the Tuesday of next calendar week
        (FRIDAY, "next Monday", day(date(2026, 12, 14))),
        (FRIDAY, "Monday", day(date(2026, 12, 14))),
        (MONDAY, "this week", (MONDAY, date(2026, 12, 13))),
        (FRIDAY, "this week", (FRIDAY, date(2026, 12, 13))),
        (MONDAY, "next week", (date(2026, 12, 14), date(2026, 12, 20))),
        (FRIDAY, "next week", (date(2026, 12, 14), date(2026, 12, 20))),
        (MONDAY, "in 3 days", day(date(2026, 12, 10))),
        (MONDAY, "in 2 weeks", day(date(2026, 12, 21))),
        (MONDAY, "December 14", day(date(2026, 12, 14))),
        (MONDAY, "14 Dec", day(date(2026, 12, 14))),
        (MONDAY, "the 14th", day(date(2026, 12, 14))),
        (DEC_28, "the 3rd", day(date(2027, 1, 3))),
        (DEC_28, "January 5", day(date(2027, 1, 5))),
        (MONDAY, "12/14", day(date(2026, 12, 14))),
        (MONDAY, "2026-12-14", day(date(2026, 12, 14))),
        (MONDAY, "December 7", day(MONDAY)),
        (MONDAY, "anything soon", (MONDAY, date(2026, 12, 20))),
        (MONDAY, "", (MONDAY, date(2026, 12, 20))),
    ],
)
def test_dates_resolve_against_today(today: date, phrase: str, expected: tuple[date, date]) -> None:
    result = parse_when(phrase, today)
    assert (result.from_date, result.to_date) == expected


def test_several_weekdays_filter_the_next_two_weeks() -> None:
    result = parse_when("Tuesday or Thursday", MONDAY)
    assert result.weekdays == {"tuesday", "thursday"}
    assert (result.from_date, result.to_date) == (MONDAY, date(2026, 12, 20))


@pytest.mark.parametrize(
    ("phrase", "after", "before", "part"),
    [
        ("after 3", time(15), None, None),
        ("after 3pm", time(15), None, None),
        ("after 10", time(10), None, None),
        ("after 10am", time(10), None, None),
        ("after 9:30", time(9, 30), None, None),
        ("after 12pm", time(12), None, None),
        ("before noon", None, time(12), None),
        ("before 11am", None, time(11), None),
        ("after noon", time(12), None, None),
        ("morning", None, None, PartOfDay.MORNING),
        ("afternoons", None, None, PartOfDay.AFTERNOON),
        ("evening", None, None, PartOfDay.EVENING),
        ("tomorrow after 3 in the afternoon", time(15), None, PartOfDay.AFTERNOON),
    ],
)
def test_time_of_day_filters(
    phrase: str, after: time | None, before: time | None, part: PartOfDay | None
) -> None:
    result = parse_when(phrase, MONDAY)
    assert (result.after, result.before, result.part_of_day) == (after, before, part)


def test_twelve_am_is_midnight() -> None:
    assert parse_when("after 12am", MONDAY).after == time(0)


def test_everything_together() -> None:
    result = parse_when("next Tuesday afternoon, after 3", MONDAY)
    assert result == When(
        date(2026, 12, 15), date(2026, 12, 15), frozenset(), PartOfDay.AFTERNOON, time(15), None
    )


@pytest.mark.parametrize(
    "phrase",
    ["February 30", "13/45", "the 45th", "2026-12-01", "after 25:00", "after 9:75"],
)
def test_unusable_phrases_are_errors_not_guesses(phrase: str) -> None:
    with pytest.raises(WhenError):
        parse_when(phrase, MONDAY)


def test_a_day_of_month_that_never_comes_is_an_error() -> None:
    with pytest.raises(WhenError, match="no upcoming day 45"):
        parse_when("the 45th", date(2026, 2, 2))


def test_the_31st_skips_months_that_lack_it() -> None:
    assert parse_when("the 31st", date(2026, 2, 2)).from_date == date(2026, 3, 31)


@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        ("before 14 December", (date(2026, 12, 14), date(2026, 12, 14), None)),
        ("until 12/20", (date(2026, 12, 20), date(2026, 12, 20), None)),
        ("after 14th", (date(2026, 12, 14), date(2026, 12, 14), None)),
        ("from 14 dec", (date(2026, 12, 14), date(2026, 12, 14), None)),
        ("before 11 on December 14", (date(2026, 12, 14), date(2026, 12, 14), time(11))),
    ],
)
def test_a_day_number_after_before_or_after_is_a_date_not_a_time(
    phrase: str, expected: tuple[date, date, time | None]
) -> None:
    result = parse_when(phrase, MONDAY)
    assert (result.from_date, result.to_date, result.before) == expected


@pytest.mark.parametrize("phrase", ["2026-02-30", "2026-13-01", "2026-00-10"])
def test_an_impossible_iso_date_is_an_unclear_date_not_a_crash(phrase: str) -> None:
    with pytest.raises(WhenError, match="not a real date"):
        parse_when(phrase, MONDAY)
