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


# ----- weeks, weekends and dates that have passed (R-124) -------------------------------------


@pytest.mark.parametrize(
    ("today", "phrase", "first", "last", "weekdays"),
    [
        # a weekday inside a week picks that day, it does not widen to the whole week
        (MONDAY, "Tuesday next week", date(2026, 12, 15), date(2026, 12, 15), set()),
        (MONDAY, "next week Tuesday afternoon", date(2026, 12, 15), date(2026, 12, 15), set()),
        (FRIDAY, "Monday next week", date(2026, 12, 14), date(2026, 12, 14), set()),
        (MONDAY, "Thursday this week", date(2026, 12, 10), date(2026, 12, 10), set()),
        (MONDAY, "Monday this week", MONDAY, MONDAY, set()),  # today is still allowed
        (
            MONDAY,
            "Tuesday or Thursday next week",
            date(2026, 12, 14),
            date(2026, 12, 20),
            {"tuesday", "thursday"},
        ),
        # weekends
        (MONDAY, "this weekend", date(2026, 12, 12), date(2026, 12, 13), set()),
        (MONDAY, "next weekend", date(2026, 12, 19), date(2026, 12, 20), set()),
        (date(2026, 12, 12), "this weekend", date(2026, 12, 12), date(2026, 12, 13), set()),
        (date(2026, 12, 13), "this weekend", date(2026, 12, 13), date(2026, 12, 13), set()),
        (date(2026, 12, 12), "next weekend", date(2026, 12, 19), date(2026, 12, 20), set()),
        (date(2026, 12, 13), "next weekend", date(2026, 12, 19), date(2026, 12, 20), set()),
        (FRIDAY, "the weekend", date(2026, 12, 12), date(2026, 12, 13), set()),
        # a date later this year, said near its end
        (MONDAY, "December 31", date(2026, 12, 31), date(2026, 12, 31), set()),
        (MONDAY, "31 Dec", date(2026, 12, 31), date(2026, 12, 31), set()),
        (MONDAY, "December 7", MONDAY, MONDAY, set()),  # today is not in the past
        # a year the patient gave is believed
        (MONDAY, "1 December 2027", date(2027, 12, 1), date(2027, 12, 1), set()),
        (MONDAY, "December 1, 2027", date(2027, 12, 1), date(2027, 12, 1), set()),
        (MONDAY, "12/1/2027", date(2027, 12, 1), date(2027, 12, 1), set()),
        (MONDAY, "2027-12-01", date(2027, 12, 1), date(2027, 12, 1), set()),
    ],
)
def test_weeks_weekends_and_explicit_years(
    today: date, phrase: str, first: date, last: date, weekdays: set[str]
) -> None:
    found = parse_when(phrase, today)
    assert (found.from_date, found.to_date) == (first, last)
    assert set(found.weekdays) == weekdays


@pytest.mark.parametrize(
    ("today", "phrase", "asks_about", "retry_with"),
    [
        (MONDAY, "December 1", "1 December 2027", "2027-12-01"),
        (MONDAY, "1 Dec", "1 December 2027", "2027-12-01"),
        (MONDAY, "12/1", "1 December 2027", "2027-12-01"),
        (DEC_28, "January 5", "5 January 2027", "2027-01-05"),
        (date(2026, 12, 31), "December 30", "30 December 2027", "2027-12-30"),
    ],
)
def test_a_date_that_has_passed_this_year_asks_about_next_year_and_never_assumes_it(
    today: date, phrase: str, asks_about: str, retry_with: str
) -> None:
    with pytest.raises(WhenError) as problem:
        parse_when(phrase, today)
    message = str(problem.value)
    assert "already passed this year" in message
    assert f"whether they mean {asks_about}" in message
    assert f"when='{retry_with}'" in message  # the retry the model is told to make parses
    assert parse_when(retry_with, today).from_date == date.fromisoformat(retry_with)


def test_a_weekday_earlier_this_week_has_passed() -> None:
    with pytest.raises(WhenError, match="Monday this week has already passed"):
        parse_when("Monday this week", date(2026, 12, 9))


def test_next_week_is_not_next_weekend() -> None:
    assert parse_when("next weekend", MONDAY) != parse_when("next week", MONDAY)
    assert parse_when("next weekend", MONDAY).from_date.weekday() == 5  # a Saturday


@pytest.mark.parametrize(
    ("today", "phrase", "first", "last"),
    [
        # spring forward: clocks change on Sunday 14 March 2027 in the seed's zone; the phrases are
        # calendar dates, so the change must not shift or lose a day
        (date(2027, 3, 10), "this week", date(2027, 3, 10), date(2027, 3, 14)),
        (date(2027, 3, 10), "next week", date(2027, 3, 15), date(2027, 3, 21)),
        (date(2027, 3, 10), "this weekend", date(2027, 3, 13), date(2027, 3, 14)),
        (date(2027, 3, 10), "Sunday this week", date(2027, 3, 14), date(2027, 3, 14)),
        (date(2027, 3, 10), "Monday next week", date(2027, 3, 15), date(2027, 3, 15)),
        (date(2027, 3, 14), "tomorrow", date(2027, 3, 15), date(2027, 3, 15)),
        # fall back: Sunday 1 November 2026
        (date(2026, 10, 28), "this weekend", date(2026, 10, 31), date(2026, 11, 1)),
        (date(2026, 10, 28), "next week", date(2026, 11, 2), date(2026, 11, 8)),
        (date(2026, 10, 28), "in 1 week", date(2026, 11, 4), date(2026, 11, 4)),
        (date(2026, 11, 1), "tomorrow", date(2026, 11, 2), date(2026, 11, 2)),
    ],
)
def test_the_weeks_around_a_clock_change_are_whole_calendar_days(
    today: date, phrase: str, first: date, last: date
) -> None:
    found = parse_when(phrase, today)
    assert (found.from_date, found.to_date) == (first, last)


# ----- leap days, and a week phrase said on a weekend (R-124) ----------------------------------


@pytest.mark.parametrize(
    ("today", "phrase", "asks_about", "why", "retry_with"),
    [
        # 29 February has passed this year, so the next one is the next leap year
        (date(2028, 3, 1), "February 29", "29 February 2032", "has already passed", "2032-02-29"),
        # it does not exist in a year that is not a leap year
        (
            date(2027, 12, 7),
            "February 29",
            "29 February 2028",
            "does not exist in 2027",
            "2028-02-29",
        ),
        (date(2026, 12, 7), "29 Feb", "29 February 2028", "does not exist in 2026", "2028-02-29"),
        (date(2028, 12, 7), "2/29", "29 February 2032", "has already passed", "2032-02-29"),
    ],
)
def test_a_leap_day_asks_about_the_next_year_it_exists(
    today: date, phrase: str, asks_about: str, why: str, retry_with: str
) -> None:
    with pytest.raises(WhenError) as problem:
        parse_when(phrase, today)
    message = str(problem.value)
    assert why in message
    assert f"whether they mean {asks_about}" in message
    assert parse_when(retry_with, today).from_date == date.fromisoformat(retry_with)


@pytest.mark.parametrize(
    ("today", "phrase", "expected"),
    [
        (date(2028, 2, 28), "February 29", date(2028, 2, 29)),  # the day before: this year's
        (date(2028, 2, 29), "February 29", date(2028, 2, 29)),  # today is not in the past
        (date(2028, 1, 1), "29 Feb", date(2028, 2, 29)),
    ],
)
def test_a_leap_day_that_is_still_ahead_this_year_is_just_that_day(
    today: date, phrase: str, expected: date
) -> None:
    found = parse_when(phrase, today)
    assert (found.from_date, found.to_date) == (expected, expected)


@pytest.mark.parametrize("phrase", ["February 30", "30 Feb", "April 31", "2/30"])
def test_a_date_that_exists_in_no_year_is_not_a_real_date(phrase: str) -> None:
    with pytest.raises(WhenError, match="not a real date"):
        parse_when(phrase, MONDAY)


SATURDAY = date(2026, 12, 12)
SUNDAY = date(2026, 12, 13)


@pytest.mark.parametrize(
    ("today", "phrase", "first", "last"),
    [
        # said on a Saturday or a Sunday, the calendar week is still Monday to Sunday
        (SATURDAY, "Tuesday next week", date(2026, 12, 15), date(2026, 12, 15)),
        (SUNDAY, "Tuesday next week", date(2026, 12, 15), date(2026, 12, 15)),
        (SATURDAY, "next week", date(2026, 12, 14), date(2026, 12, 20)),
        (SUNDAY, "next week", date(2026, 12, 14), date(2026, 12, 20)),
        (SATURDAY, "Sunday this week", SUNDAY, SUNDAY),
        (SUNDAY, "Sunday this week", SUNDAY, SUNDAY),
        (SATURDAY, "this week", SATURDAY, SUNDAY),
        (SUNDAY, "this week", SUNDAY, SUNDAY),
        (SUNDAY, "Monday next week", date(2026, 12, 14), date(2026, 12, 14)),
    ],
)
def test_week_phrases_said_on_a_weekend(today: date, phrase: str, first: date, last: date) -> None:
    found = parse_when(phrase, today)
    assert (found.from_date, found.to_date) == (first, last)


@pytest.mark.parametrize("today", [SATURDAY, SUNDAY])
def test_an_earlier_day_of_this_week_has_passed_on_a_weekend(today: date) -> None:
    with pytest.raises(WhenError, match="already passed"):
        parse_when("Monday this week", today)
