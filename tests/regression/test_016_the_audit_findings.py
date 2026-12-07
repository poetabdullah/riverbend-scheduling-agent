"""[016] Three defects a whole-repo audit found, each reproduced from the outside.

The fuller tests are in the unit and agent layers; these name the bugs so they cannot return.
"""

from __future__ import annotations

from datetime import date

import pytest

from riverbend.agent.dates import WhenError, parse_when

MONDAY = date(2026, 12, 7)


def test_a_weekday_named_with_next_week_is_that_day_not_the_whole_week() -> None:
    found = parse_when("Tuesday next week", MONDAY)
    assert (found.from_date, found.to_date) == (date(2026, 12, 15), date(2026, 12, 15))


def test_next_weekend_is_saturday_and_sunday_not_next_week() -> None:
    found = parse_when("next weekend", MONDAY)
    assert (found.from_date, found.to_date) == (date(2026, 12, 19), date(2026, 12, 20))


def test_a_date_that_has_passed_is_never_quietly_moved_to_next_year() -> None:
    with pytest.raises(WhenError, match="whether they mean 1 December 2027"):
        parse_when("December 1", MONDAY)
