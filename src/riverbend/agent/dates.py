"""Relative date resolution (R-124): code, not the model, turns "next Tuesday after 3" into a range.

Rules (A-21), with today as the hospital-zone date from the injected clock:
- "today", "tomorrow", "in N days", "in N weeks".
- A bare or "this" weekday is the next such day after today: on a Tuesday, "Tuesday" is a week out.
- "next <weekday>" is that weekday in the next calendar week (Monday to Sunday).
- "this week" is today to Sunday; "next week" is the next Monday to Sunday. A weekday inside
  either picks that day ("Tuesday next week"); several weekdays filter the week.
- "this weekend" is the coming Saturday and Sunday (today, on a weekend day); "next weekend" is
  the Saturday and Sunday of the next calendar week.
- Explicit dates: "December 14", "14 Dec 2027", "12/14", "2026-12-14", "the 14th" (next such day).
  A month and day with no year that has already passed this year is an error that asks whether
  the patient means next year; it is never moved to next year silently.
- Several weekdays ("Tuesday or Thursday") filter the next 14 days.
- "after 3" means 15:00 (hours 1 to 7 are read as afternoon); "before noon", "morning", "evening".
- With no date at all, the range is the next 14 days; a past date is an error, not a guess.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, time, timedelta

from riverbend.domain.scheduling import PartOfDay

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MONTHS = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
)  # fmt: skip
DEFAULT_SPAN_DAYS = 14


class WhenError(ValueError):
    """The phrase named a date that cannot be used; the message is safe to show the model."""


@dataclass(frozen=True)
class When:
    from_date: date
    to_date: date
    weekdays: frozenset[str] = frozenset()
    part_of_day: PartOfDay | None = None
    after: time | None = None
    before: time | None = None


_TIME = r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?"
_AFTER = re.compile(rf"\b(?:after|from|starting)\s+(noon|{_TIME})")
_BEFORE = re.compile(rf"\b(?:before|by|until)\s+(noon|{_TIME})")
_DAY_CONTEXT = re.compile(
    r"\s*(?:/|(?:st|nd|rd|th)\b|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b)"
)
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_SLASH = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b")
_ORD = r"(\d{1,2})(?:st|nd|rd|th)?"
_YEAR = r"(?:,?\s+(\d{4}))?"
_MONTH_NAMES = "|".join(m[:3] for m in MONTHS)
_MONTH_FIRST = re.compile(rf"\b({_MONTH_NAMES})[a-z]*\.?\s+{_ORD}{_YEAR}\b")
_DAY_FIRST = re.compile(rf"\b{_ORD}\s+(?:of\s+)?({_MONTH_NAMES})[a-z]*{_YEAR}\b")
_NEXT_WEEK = re.compile(r"\bnext\s+week\b")
_THIS_WEEK = re.compile(r"\bthis\s+week\b")
_WEEKEND = re.compile(r"\b(next\s+)?weekend\b")
_THE_DAY = re.compile(r"\b(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)\b")
_IN_N = re.compile(r"\bin\s+(\d{1,2})\s+(day|days|week|weeks)\b")


def _clock(match: re.Match[str], offset: int) -> time:
    word = match.group(offset)
    if word == "noon":
        return time(12, 0)
    hour, minute, suffix = (
        int(match.group(offset + 1)),
        int(match.group(offset + 2) or 0),
        match.group(offset + 3),
    )
    if suffix == "pm" and hour < 12:
        hour += 12
    elif suffix == "am" and hour == 12:
        hour = 0
    elif suffix is None and 1 <= hour <= 7:
        hour += 12  # clinic hours start at 8: "after 3" means 3 pm
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise WhenError(f"{match.group(0)!r} is not a valid time")
    return time(hour, minute)


def _find_clock(pattern: re.Pattern[str], text: str) -> re.Match[str] | None:
    """The first time of day after a word like "after" or "before". A bare number followed by a
    month, an ordinal or a slash is a date ("before 14 December", "until 12/20"), not a time."""
    for match in pattern.finditer(text):
        bare = match.group(1) != "noon" and match.group(3) is None and match.group(4) is None
        if bare and _DAY_CONTEXT.match(text, match.end()):
            continue
        return match
    return None


def _real_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _make_date(year: int | None, month: int, day: int, today: date) -> date:
    """A date the patient named. Without a year it is this year's; if that has passed, or does not
    exist this year (29 February), the patient is asked whether they mean the next year it exists,
    because guessing it would book the wrong year."""
    if year is not None:
        found = _real_date(year, month, day)
        if found is None:
            raise WhenError(f"{month}/{day} is not a real date")
        return found
    this_year = _real_date(today.year, month, day)
    if this_year is not None and this_year >= today:
        return this_year
    following = next(
        (d for y in range(today.year + 1, today.year + 9) if (d := _real_date(y, month, day))),
        None,
    )  # eight years always reach a leap day
    if following is None:
        raise WhenError(f"{month}/{day} is not a real date")
    named = f"{day} {following:%B}"
    why = "has already passed this year" if this_year else f"does not exist in {today.year}"
    raise WhenError(
        f"{named} {why}. Ask the patient whether they mean {named} {following.year}; if they "
        f"say yes, call find_slots again with when='{following.isoformat()}'. Do not assume."
    )


def _next_weekday(today: date, name: str, *, next_week: bool) -> date:
    target = WEEKDAYS.index(name)
    if next_week:
        monday_next = today + timedelta(days=7 - today.weekday())
        return monday_next + timedelta(days=target)
    ahead = (target - today.weekday()) % 7
    return today + timedelta(days=ahead or 7)


def _month_number(prefix: str) -> int:
    return next(i for i, name in enumerate(MONTHS, start=1) if name.startswith(prefix))


def _named_weekdays(text: str) -> list[str]:
    return [d for d in WEEKDAYS if re.search(rf"\b{d}s?\b", text)]


def _this_weekend(today: date) -> tuple[date, date]:
    """The coming Saturday and Sunday; on a weekend day, what is left of this one."""
    if today.weekday() == WEEKDAYS.index("sunday"):
        return today, today
    saturday = today + timedelta(days=max(0, WEEKDAYS.index("saturday") - today.weekday()))
    return saturday, saturday + timedelta(days=1)


def _in_week(
    first: date, last: date, named: list[str], today: date
) -> tuple[date, date, frozenset[str]]:
    """A week range narrowed by the weekdays the patient named: one weekday picks that day."""
    if len(named) > 1:
        return first, last, frozenset(named)
    monday = last - timedelta(days=6)
    day = monday + timedelta(days=WEEKDAYS.index(named[0]))
    if day < today:
        raise WhenError(f"{named[0].capitalize()} this week has already passed ({day.isoformat()})")
    return day, day, frozenset()


def _span(today: date, text: str) -> tuple[date, date, frozenset[str]] | None:  # noqa: C901 - one branch per phrase form
    if match := _ISO.search(text):
        try:
            day = date(int(match[1]), int(match[2]), int(match[3]))
        except ValueError:
            raise WhenError(f"{match[0]} is not a real date") from None
        return day, day, frozenset()
    if match := _MONTH_FIRST.search(text):
        year = int(match[3]) if match[3] else None
        day = _make_date(year, _month_number(match[1]), int(match[2]), today)
        return day, day, frozenset()
    if match := _DAY_FIRST.search(text):
        year = int(match[3]) if match[3] else None
        day = _make_date(year, _month_number(match[2]), int(match[1]), today)
        return day, day, frozenset()
    if match := _SLASH.search(text):
        year = int(match[3]) if match[3] else None
        day = _make_date(year, int(match[1]), int(match[2]), today)
        return day, day, frozenset()
    if match := _THE_DAY.search(text):
        number = int(match[1])
        for months_ahead in (0, 1, 2):
            month = (today.month - 1 + months_ahead) % 12 + 1
            year = today.year + (today.month - 1 + months_ahead) // 12
            try:
                day = date(year, month, number)
            except ValueError:
                continue
            if day >= today:
                return day, day, frozenset()
        raise WhenError(f"there is no upcoming day {number}")
    if match := _IN_N.search(text):
        count = int(match[1]) * (7 if match[2].startswith("week") else 1)
        day = today + timedelta(days=count)
        return day, day, frozenset()
    if "tomorrow" in text:
        return today + timedelta(days=1), today + timedelta(days=1), frozenset()
    if re.search(r"\btoday\b|\btonight\b", text):
        return today, today, frozenset()
    if match := _WEEKEND.search(text):
        if match[1]:
            saturday = today + timedelta(days=7 - today.weekday() + WEEKDAYS.index("saturday"))
            return saturday, saturday + timedelta(days=1), frozenset()
        first, last = _this_weekend(today)
        return first, last, frozenset()
    named = _named_weekdays(text)
    if _NEXT_WEEK.search(text):
        monday = today + timedelta(days=7 - today.weekday())
        first, last = monday, monday + timedelta(days=6)
        return _in_week(first, last, named, today) if named else (first, last, frozenset())
    if _THIS_WEEK.search(text):
        first, last = today, today + timedelta(days=6 - today.weekday())
        return _in_week(first, last, named, today) if named else (first, last, frozenset())
    if len(named) == 1:
        day = _next_weekday(today, named[0], next_week="next " + named[0] in text)
        return day, day, frozenset()
    if len(named) > 1:
        return today, today + timedelta(days=DEFAULT_SPAN_DAYS - 1), frozenset(named)
    return None


def parse_when(phrase: str, today: date) -> When:
    """Turn what the patient said into a date range and filters. Raises WhenError if unusable."""
    text = " ".join(phrase.lower().replace(",", " ").split())
    after = before = None
    if match := _find_clock(_AFTER, text):
        after = _clock(match, 1)
        text = text.replace(match.group(0), " ")
    if match := _find_clock(_BEFORE, text):
        before = _clock(match, 1)
        text = text.replace(match.group(0), " ")
    part = next((p for p in PartOfDay if re.search(rf"\b{p.value}s?\b", text)), None)
    found = _span(today, text)
    if found is None:
        start, end, weekdays = (
            today,
            today + timedelta(days=DEFAULT_SPAN_DAYS - 1),
            frozenset[str](),
        )
    else:
        start, end, weekdays = found
    if end < today:
        raise WhenError(f"{start.isoformat()} has already passed")
    return When(max(start, today), end, weekdays, part, after, before)
