"""Which of several appointments did the patient mean? (R-22)

A conservative reading of one patient message: it names an appointment only if it points to
exactly one. Cues are the weekday, the date, the type and an ordinal ("the second one"). Each
kind of cue gives a set of appointments; the answer is the one appointment all the cues agree on.
Anything else (no cue, two appointments, cues that disagree) is "not named", and the agent asks.
A false "not named" costs one more question; a false "named" is still stopped by the read-back
and the patient's yes, so the reading errs towards asking.

Times come from the API in the hospital's zone (R-103), so a weekday or date read from the offset
is the clinic's own.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # state imports this module to name the chosen appointment
    from riverbend.agent.state import AppointmentRef

ORDINALS = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2}
LAST = ("last", "latest")
ONE_OF_THEM = r"(?:one|appointment|visit|booking)"  # "the second one", never "my last name"
GENERIC_NAME_WORDS = frozenset({"visit", "work", "appointment"})
SUFFIX = r"(?:st|nd|rd|th)"
MONTHS = "january|february|march|april|may|june|july|august|september|october|november|december"
YEAR = r"\d{4}"
# "16 March 1985" and "March 16th 1985": a date with its month, whatever the month or year.
DATE_WITH_MONTH = re.compile(
    rf"\b\d{{1,2}}{SUFFIX}? (?:of )?(?:{MONTHS})(?: {YEAR})?\b"
    rf"|\b(?:{MONTHS}) \d{{1,2}}{SUFFIX}?(?: {YEAR})?\b"
)


def normalise(text: str) -> str:
    """Lower case, hyphens as spaces, no punctuation, single spaces."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower().replace("-", " ")).split())


def type_cue(type_name: str) -> str:
    """The words a patient uses for a type: its name without a generic last word."""
    words = normalise(type_name).split()
    while len(words) > 1 and words[-1] in GENERIC_NAME_WORDS:
        words.pop()
    return " ".join(words)


def _has(words: str, phrase: str) -> bool:
    return re.search(rf"\b{re.escape(phrase)}\b", words) is not None


def _names_date(words: str, when: datetime) -> bool:
    """The day with its month ("16 december", "december 16th"), or as a bare ordinal ("the 16th").
    A date followed by another year is a date of birth, and a day with some other month is not
    this appointment's, so neither counts."""
    day, month, year = when.day, when.strftime("%B").lower(), when.year
    own_year = rf"(?: {year}\b|(?! {YEAR}\b))"
    with_month = (
        rf"\b{day}{SUFFIX}? (?:of )?{month}{own_year}",
        rf"\b{month} {day}{SUFFIX}?\b{own_year}",
    )
    if any(re.search(pattern, words) for pattern in with_month):
        return True
    bare = DATE_WITH_MONTH.sub(" ", words)  # a bare "16th" must not be part of another date
    return re.search(rf"\b{day}{SUFFIX}\b", bare) is not None


def _ordinal_positions(words: str, count: int) -> set[int]:
    """Positions named by "the second one" and the like. An ordinal word alone does not count
    ("my last name", "give me a second"), but two different ones in a message are kept so that
    "the first and the second" stays ambiguous."""
    pairs = [*ORDINALS.items(), *((word, count - 1) for word in LAST)]
    alone = {position for word, position in pairs if _has(words, word)}
    with_noun = {
        position for word, position in pairs if re.search(rf"\b{word} {ONE_OF_THEM}\b", words)
    }
    found = alone if len(alone) > 1 else with_noun
    return {position for position in found if position < count}


def _by_type(words: str, appointments: Sequence[AppointmentRef]) -> set[str]:
    """Appointments whose type the message names; a longer name wins over one inside it
    ("sports physical" over "physical")."""
    cues = {ref.handle: type_cue(ref.type_name) for ref in appointments}
    named = {handle: cue for handle, cue in cues.items() if cue and _has(words, cue)}
    return {
        handle
        for handle, cue in named.items()
        if not any(cue != other and cue in other for other in named.values())
    }


def resolve_choice(text: str, appointments: Sequence[AppointmentRef]) -> str | None:
    """The handle of the one appointment the message names, or None if it names none or several.

    "The first one" means the earliest, "the last one" the latest."""
    words = normalise(text)
    weekday: set[str] = set()
    date: set[str] = set()
    for ref in appointments:
        when = datetime.fromisoformat(ref.start)
        if _has(words, when.strftime("%A").lower()):
            weekday.add(ref.handle)
        if _names_date(words, when):
            date.add(ref.handle)
    in_date_order = sorted(appointments, key=lambda ref: datetime.fromisoformat(ref.start))
    ordinal = {in_date_order[i].handle for i in _ordinal_positions(words, len(in_date_order))}
    found = [hits for hits in (weekday, date, _by_type(words, appointments), ordinal) if hits]
    if not found:
        return None
    agreed = set.intersection(*found)
    return next(iter(agreed)) if len(agreed) == 1 else None
