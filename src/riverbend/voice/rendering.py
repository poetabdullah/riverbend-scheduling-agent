"""Render a reply for the ear: numbers, times, dates, phone numbers and codes become words (A-41).

The speech engine has no English number handling and silently drops what it cannot say, so
"12:00 PM" was spoken as "PM" and a confirmation code vanished (R-185, R-186, R-192). This runs in
the voice layer, never in the agent, so the text the page shows and the transcripts are unchanged.
Pure functions over strings; no model, no clock, no I/O. `render_for_speech` never raises: a
number too large for words is read digit by digit.
"""

from __future__ import annotations

import calendar
import re
import unicodedata
from typing import Final

from riverbend.domain.verification import CODE_ALPHABET, CODE_LENGTH, HANDOFF_REFERENCE_LENGTH

# fmt: off
_ONES: Final = (
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
    "nineteen",
)
_TENS: Final = (
    "zero", "ten", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety",
)
_ORDINAL_SPECIAL: Final = {
    "one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth",
    "nine": "ninth", "twelve": "twelfth",
}
NATO: Final = {
    "A": "Alpha", "B": "Bravo", "C": "Charlie", "D": "Delta", "E": "Echo", "F": "Foxtrot",
    "G": "Golf", "H": "Hotel", "I": "India", "J": "Juliet", "K": "Kilo", "L": "Lima",
    "M": "Mike", "N": "November", "O": "Oscar", "P": "Papa", "Q": "Quebec", "R": "Romeo",
    "S": "Sierra", "T": "Tango", "U": "Uniform", "V": "Victor", "W": "Whiskey", "X": "X ray",
    "Y": "Yankee", "Z": "Zulu",
}
TIME_ZONES: Final = {
    "MST": "Mountain Time", "MDT": "Mountain Time", "EST": "Eastern Time", "EDT": "Eastern Time",
    "CST": "Central Time", "CDT": "Central Time", "PST": "Pacific Time", "PDT": "Pacific Time",
}
# fmt: on
MAX_SPOKEN_NUMBER: Final = 999_999
_DIGIT_WORDS: Final = _ONES[:10]
_MONTH_NAMES: Final = tuple(calendar.month_name)[1:]
_MONTHS: Final = "|".join(_MONTH_NAMES)
_CODE_CHARS: Final = re.escape(CODE_ALPHABET)
_SPELLED_ITEM: Final = r"(?:[A-Z]|zero|one|two|three|four|five|six|seven|eight|nine|\d)"
_SPELLED_MIN: Final = 5  # a code is 6 to 8 characters: the first items, then the last one

_HANDOFF = re.compile(rf"\bHO-[{_CODE_CHARS}]{{{HANDOFF_REFERENCE_LENGTH}}}\b")
_ISO_DATETIME = re.compile(
    r"\b(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?"
)
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_US_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_PHONE = re.compile(
    r"(?<![\d-])(?:\+?(1)[\s.-]+)?\(?(\d{3})\)?[\s.-]*(\d{3})[\s.-]*(\d{4})(?![\d-])"
)
_PHONE_LOCAL = re.compile(r"(?<![\d-])(\d{3})-(\d{4})(?![\d-])")
_SPELLED_RUN = re.compile(
    rf"(?<![A-Za-z0-9])(?:{_SPELLED_ITEM}(?:,\s*|\s+)){{{_SPELLED_MIN},{CODE_LENGTH - 1}}}"
    rf"{_SPELLED_ITEM}(?![A-Za-z0-9])"
)
_CODE = re.compile(rf"(?<![A-Za-z0-9])[{_CODE_CHARS}]{{{CODE_LENGTH}}}(?![A-Za-z0-9])")
_MERIDIEM_TIME = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s?([AaPp])\.?[Mm]\b")
_BARE_TIME = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b")
_ZONE = re.compile(rf"\b({'|'.join(TIME_ZONES)})\b")
_DAY_MONTH = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTHS})\b")
_MONTH_DAY = re.compile(rf"\b({_MONTHS})\s+(\d{{1,2}})(?:st|nd|rd|th)?\b")
_ORDINAL = re.compile(r"\b(\d+)(?:st|nd|rd|th)\b")
_COMMA_NUMBER = re.compile(r"\b\d{1,3}(?:,\d{3})+\b")
_DOLLARS = re.compile(r"\$(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{2}))?")
_PERCENT = re.compile(r"(\d+)(?:\.(\d+))?\s?%")
_NUMBER = re.compile(r"\b(\d+)(?:\.(\d+))?\b")
# Emergency and crisis lines are said digit by digit: "nine one one", never "nine hundred eleven".
# Only a number standing alone: the same digits inside a code or a reference (HO-1NY988) belong
# to it.
_SERVICE_NUMBER = re.compile(
    r"(?<![A-Za-z0-9-])(?<!\d[.,])(911|988)(?![A-Za-z0-9]|-[A-Za-z0-9]|[.,]\d|\s?%)"
)
_NEGATIVE = re.compile(r"(?<![\w])-(?=\d)")
_PLUS = re.compile(r"(?<=\d)\+")
_SYMBOLS: Final = {"<": " less than ", ">": " more than ", "~": " about ", "°": " degree ",
                   "#": " number ", "@": " at ", "&": " and "}  # fmt: skip


def cardinal(number: int) -> str:
    """0 to 999,999 in words ("two hundred fourteen")."""
    if number < 0 or number > MAX_SPOKEN_NUMBER:
        raise ValueError(f"cardinal supports 0 to {MAX_SPOKEN_NUMBER}")
    if number < 20:
        return _ONES[number]
    if number < 100:
        tens, ones = divmod(number, 10)
        return _TENS[tens] + (f" {_ONES[ones]}" if ones else "")
    if number < 1000:
        hundreds, rest = divmod(number, 100)
        return f"{_ONES[hundreds]} hundred" + (f" {cardinal(rest)}" if rest else "")
    thousands, rest = divmod(number, 1000)
    return f"{cardinal(thousands)} thousand" + (f" {cardinal(rest)}" if rest else "")


def digits(text: str) -> str:
    """Digit by digit ("zero one four")."""
    return " ".join(_DIGIT_WORDS[unicodedata.digit(char)] for char in text if char.isdigit())


def say_integer(text: str) -> str:
    """A whole number in words; one too large for words is read digit by digit."""
    value = int(text)
    return cardinal(value) if value <= MAX_SPOKEN_NUMBER else digits(text)


def ordinal(number: int) -> str:
    if number > MAX_SPOKEN_NUMBER:
        return digits(str(number)) + " th"
    words = cardinal(number).split()
    last = words[-1]
    if last in _ORDINAL_SPECIAL:
        words[-1] = _ORDINAL_SPECIAL[last]
    elif last.endswith("y"):
        words[-1] = last[:-1] + "ieth"
    else:
        words[-1] = last + "th"
    return " ".join(words)


def year_words(year: int) -> str:
    """1985 is "nineteen eighty five", 2005 "two thousand five", 2026 "twenty twenty six"."""
    if year % 1000 == 0:
        return f"{cardinal(year // 1000)} thousand"
    if 2000 < year < 2010:
        return f"two thousand {cardinal(year - 2000)}"
    first, second = divmod(year, 100)
    if second == 0:
        return f"{cardinal(first)} hundred"
    return f"{cardinal(first)} {'oh ' if second < 10 else ''}{cardinal(second)}"


def clock(hour: int, minute: int, meridiem: str) -> str:
    """A time of day: "twelve noon", "eight o'clock in the morning", "three thirty in the evening".

    `meridiem` is "AM", "PM", or "" when the writer did not say (then no part of the day is
    added: "two o'clock"). Words for the part of the day replace "A M" and "P M" because a spoken
    "a" is the article, and the long form is what a receptionist says."""
    hour12 = hour % 12 or 12
    if hour12 == 12 and minute == 0 and meridiem:
        return "twelve noon" if meridiem == "PM" else "twelve midnight"
    spoken = _ONES[hour12]
    if minute == 0:
        spoken += " o'clock"
    elif minute < 10:
        spoken += f" oh {_ONES[minute]}"
    else:
        spoken += f" {cardinal(minute)}"
    if meridiem == "AM":
        return f"{spoken} in the morning"
    if meridiem == "PM":
        return f"{spoken} in the {'afternoon' if hour12 == 12 or hour12 < 6 else 'evening'}"
    return spoken


def clock_24h(hour: int, minute: int) -> str:
    return clock(hour, minute, "PM" if hour >= 12 else "AM")


def spell(characters: str) -> str:
    """A code letter by letter, in groups of four: "four, M as in Mike, ..., then ..."."""
    spoken = [
        f"{char} as in {NATO[char]}" if char.isalpha() else _DIGIT_WORDS[int(char)]
        for char in characters.upper()
        if char.isalnum()
    ]
    groups = [", ".join(spoken[i : i + 4]) for i in range(0, len(spoken), 4)]
    return ", then ".join(groups)


def _spelled_run(match: re.Match[str]) -> str:
    """ "S, G, P, M, H, B, one, zero" (how the agent may write a code) in the same spoken form."""
    items = re.findall(_SPELLED_ITEM, match[0])
    if not any(len(item) == 1 and item.isupper() for item in items):
        return match[0]  # a plain count ("one, two, three, four, five, six")
    chars = "".join(item if len(item) == 1 else str(_DIGIT_WORDS.index(item)) for item in items)
    return spell(chars)


def _meridiem_time(match: re.Match[str]) -> str:
    hour, minute, meridiem = int(match[1]), int(match[2] or 0), match[3].upper() + "M"
    if 1 <= hour <= 12:
        return clock(hour, minute, meridiem)
    if 13 <= hour <= 23:  # "13:00 PM": the 24-hour clock wins and the suffix is redundant
        return clock_24h(hour, minute)
    return match[0]


def _bare_time(match: re.Match[str]) -> str:
    """A time with no AM or PM. A leading zero or an hour past 12 means the 24-hour clock ("08:00",
    "17:00"); otherwise the part of the day is unknown and none is said ("2:00")."""
    hour, minute = int(match[1]), int(match[2])
    if hour >= 13 or hour == 0 or match[1].startswith("0"):
        return clock_24h(hour, minute)
    return clock(hour, minute, "")


def _valid_date(year: int, month: int, day: int) -> bool:
    return 1 <= month <= 12 and 1 <= day <= calendar.monthrange(year, month)[1]


def _date_words(year: int, month: int, day: int) -> str:
    return f"{_MONTH_NAMES[month - 1]} {ordinal(day)}, {year_words(year)}"


def _iso_date(match: re.Match[str]) -> str:
    year, month, day = int(match[1]), int(match[2]), int(match[3])
    return _date_words(year, month, day) if _valid_date(year, month, day) else match[0]


def _iso_datetime(match: re.Match[str]) -> str:
    year, month, day = int(match[1]), int(match[2]), int(match[3])
    hour, minute = int(match[4]), int(match[5])
    if not (_valid_date(year, month, day) and hour < 24 and minute < 60):
        return match[0]
    return f"{_date_words(year, month, day)} at {clock_24h(hour, minute)}"


def _us_date(match: re.Match[str]) -> str:
    month, day, year = int(match[1]), int(match[2]), int(match[3])
    return _date_words(year, month, day) if _valid_date(year, month, day) else match[0]


def _phone(match: re.Match[str]) -> str:
    groups = [digits(match[2]), digits(match[3]), digits(match[4])]
    return ", ".join(([digits(match[1])] if match[1] else []) + groups)


def _decimal(whole: str, fraction: str | None) -> str:
    # A postal code, a long id or a number with a leading zero is read digit by digit.
    if len(whole) == 5 or (len(whole) > 1 and whole.startswith("0")):
        spoken = digits(whole)
    elif len(whole) == 4 and fraction is None and 1900 <= int(whole) <= 2099:
        spoken = year_words(int(whole))
    else:
        spoken = say_integer(whole)
    return f"{spoken} point {digits(fraction)}" if fraction is not None else spoken


def _dollars(match: re.Match[str]) -> str:
    spoken = f"{say_integer(match[1].replace(',', ''))} dollars"
    return spoken + (f" and {say_integer(match[2])} cents" if match[2] else "")


def contains_code(text: str) -> bool:
    """True if `text` holds a confirmation code or handoff reference, however it is written."""
    if _HANDOFF.search(text) or _CODE.search(text):
        return True
    return any(_spelled_run(match) != match[0] for match in _SPELLED_RUN.finditer(text))


def render_for_speech(text: str) -> str:
    """The same sentence with every number, time, date, phone number and code written as words."""
    text = _SERVICE_NUMBER.sub(lambda m: digits(m[1]), text)
    text = _HANDOFF.sub(lambda m: spell(m[0].replace("-", "")), text)
    text = _ISO_DATETIME.sub(_iso_datetime, text)
    text = _ISO_DATE.sub(_iso_date, text)
    text = _US_DATE.sub(_us_date, text)
    text = _PHONE.sub(_phone, text)
    text = _PHONE_LOCAL.sub(lambda m: f"{digits(m[1])}, {digits(m[2])}", text)
    text = _SPELLED_RUN.sub(_spelled_run, text)
    text = _CODE.sub(lambda m: spell(m[0]), text)
    text = _MERIDIEM_TIME.sub(_meridiem_time, text)
    text = _BARE_TIME.sub(_bare_time, text)
    text = _ZONE.sub(lambda m: TIME_ZONES[m[1]], text)
    text = _DAY_MONTH.sub(lambda m: f"the {ordinal(int(m[1]))} of {m[2]}", text)
    text = _MONTH_DAY.sub(lambda m: f"{m[1]} {ordinal(int(m[2]))}", text)
    text = _ORDINAL.sub(lambda m: ordinal(int(m[1])), text)
    text = _DOLLARS.sub(_dollars, text)
    text = _COMMA_NUMBER.sub(lambda m: say_integer(m[0].replace(",", "")), text)
    text = _PERCENT.sub(lambda m: f"{_decimal(m[1], m[2])} percent", text)
    text = _PLUS.sub(" plus", text)
    text = _NEGATIVE.sub(" minus ", text)
    for symbol, words in _SYMBOLS.items():
        text = text.replace(symbol, words)
    text = _NUMBER.sub(lambda m: _decimal(m[1], m[2]), text)
    return " ".join(text.split())
