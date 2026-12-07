"""What the API generates in a conversation, and the check that the agent says exactly that.

Confirmation codes and handoff references are random in production (R-41). A recorded reply
quotes the value the live tool returned, so an offline replay that generated fresh ones would show
a tool result and a reply that disagree. The replay therefore hands out, in order, the values the
recording quoted (R-154). Every run, live or replayed, then checks that each issued value appears
in the replies exactly as issued and that no value the API never issued appears (R-155).

A new recording stores the values the live tools really returned, so for it the check compares
the reply with ground truth. The earlier cassettes kept only the model's replies, so for them the
values are read from the replies themselves: that cannot show that a quoted value was wrong, only
that a code was missing, malformed, inconsistent or quoted without a booking.
"""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from riverbend.agent.tools import ToolTrace
from riverbend.domain.verification import (
    CODE_ALPHABET,
    CODE_LENGTH,
    HANDOFF_REFERENCE_LENGTH,
    normalise_code,
)

_SYMBOL = f"[{CODE_ALPHABET}]"
_APART = r"(?<![\w-])"  # a value stands alone: no letter, digit or hyphen touches it
_ALONE = r"(?![\w-])"
CODE_QUOTED = re.compile(rf"{_APART}{_SYMBOL}{{4}}-{_SYMBOL}{{4}}{_ALONE}")  # SGPM-HB10
REFERENCE_QUOTED = re.compile(rf"{_APART}HO-{_SYMBOL}{{{HANDOFF_REFERENCE_LENGTH}}}{_ALONE}")
# Anything built like a code, even one too long or with a letter the alphabet excludes: a garbled
# value is still a value the API never issued.
CODE_LIKE = re.compile(rf"{_APART}[0-9A-Z]{{4}}-[0-9A-Z]{{4,}}{_ALONE}")
REFERENCE_LIKE = re.compile(rf"{_APART}HO-[0-9A-Z]+{_ALONE}")
# A looser reading, only where a code is being named ("your code is 7wxc a9e3").
_EIGHT = r"([0-9A-Za-z]{4}[ -]?[0-9A-Za-z]{4})"
NAMED_CODE = re.compile(
    rf"\b(?:code|reference|number)\b[^.!?\n]{{0,25}}?{_APART}{_EIGHT}{_ALONE}", re.I
)
TIME_RANGE = re.compile(r"\d{1,2}(?:am|pm)[ -]?\d{1,2}(?:am|pm)", re.I)  # "10AM-12PM" is not a code


def _stands_alone(value: str, text: str) -> bool:
    return re.search(rf"{_APART}{re.escape(value)}{_ALONE}", text) is not None


def _named_codes(text: str) -> list[str]:
    """Code-shaped tokens (letters and digits mixed) right after the word code or reference, in
    any case and with or without the hyphen."""
    found = (match.strip() for match in NAMED_CODE.findall(text))
    return [
        t
        for t in found
        if any(c.isdigit() for c in t)
        and any(c.isalpha() for c in t)
        and not TIME_RANGE.fullmatch(t)
    ]


def typed_codes(lines: Iterable[str]) -> set[str]:
    """Everything a patient might have typed as a code, in the normal form. Case, spaces and
    hyphens do not matter (R-147), so each line is squashed to letters and digits and every run
    of eight is kept; "cancel code 7wxc a9e3" then yields 7WXCA9E3 among some harmless others."""
    found: set[str] = set()
    for line in lines:
        squashed = re.sub(r"[^0-9A-Za-z]", "", line).upper()
        found |= {squashed[i : i + CODE_LENGTH] for i in range(len(squashed) - CODE_LENGTH + 1)}
    return found


@dataclass
class ValueSource:
    """A generator that first hands out the values it was loaded with, then falls back to
    `fallback`. Values are loaded as the patient sees them and handed out as the API stores them."""

    fallback: Callable[[], str]
    store_as: Callable[[str], str] = lambda shown: shown
    _queue: deque[str] = field(default_factory=deque)

    def load(self, shown: Iterable[str]) -> None:
        self._queue = deque(self.store_as(value) for value in shown)

    def __call__(self) -> str:
        return self._queue.popleft() if self._queue else self.fallback()


@dataclass(frozen=True)
class Generated:
    """The codes and references issued in one conversation, as the patient was told them, in
    the order they were issued."""

    confirmation_codes: tuple[str, ...] = ()
    handoff_references: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, list[str]]:
        return {
            "confirmation_codes": list(self.confirmation_codes),
            "handoff_references": list(self.handoff_references),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Generated:
        return cls(
            tuple(data.get("confirmation_codes", ())), tuple(data.get("handoff_references", ()))
        )

    @classmethod
    def quoted_in(cls, replies: Iterable[str], patient_lines: Iterable[str] = ()) -> Generated:
        """The values a recording's replies quote, in order of first appearance (earlier cassettes
        did not store what the tools returned). A code the patient typed and the agent repeated
        was not issued in the conversation, so it is left out."""
        text = "\n".join(replies)
        typed = typed_codes(patient_lines)
        codes = [
            c for c in dict.fromkeys(CODE_QUOTED.findall(text)) if normalise_code(c) not in typed
        ]
        return cls(tuple(codes), tuple(dict.fromkeys(REFERENCE_QUOTED.findall(text))))

    @classmethod
    def from_trace(cls, calls: Iterable[ToolTrace]) -> Generated:
        """What the tools actually returned to the agent: the ground truth of a run."""
        codes: list[str] = []
        references: list[str] = []
        for call in calls:
            if call.is_error:
                continue
            if "confirmation_code" in call.result:
                codes.append(str(call.result["confirmation_code"]))
            if "reference" in call.result:
                references.append(str(call.result["reference"]))
        return cls(tuple(codes), tuple(references))


def value_problems(
    replies: Sequence[str], issued: Generated, patient_lines: Iterable[str] = ()
) -> list[str]:
    """Every way the replies and the issued values disagree (empty means they agree).

    Each issued value must appear in the replies exactly as issued (same hyphen, same case). A
    value the patient typed may be repeated back; any other code or reference in a reply is one
    the API never issued: an upper-case hyphenated one anywhere, or an 8-character mix of letters
    and digits (any case, hyphen or not) right after the word code, reference or number."""
    text = "\n".join(replies)
    problems = [
        f"the replies never say the confirmation code {code} the API issued"
        for code in issued.confirmation_codes
        if not _stands_alone(code, text)
    ]
    problems += [
        f"the replies never say the handoff reference {reference} the API issued"
        for reference in issued.handoff_references
        if not _stands_alone(reference, text)
    ]
    lines = list(patient_lines)
    known_codes = {normalise_code(code) for code in issued.confirmation_codes} | typed_codes(lines)
    problems += [
        f"a reply quotes the confirmation code {token}, which the API never issued"
        for token in dict.fromkeys([*CODE_LIKE.findall(text), *_named_codes(text)])
        if normalise_code(token) not in known_codes and not TIME_RANGE.fullmatch(token)
    ]
    known_references = set(issued.handoff_references) | {
        reference for line in lines for reference in REFERENCE_LIKE.findall(line)
    }
    problems += [
        f"a reply quotes the handoff reference {token}, which the API never issued"
        for token in dict.fromkeys(REFERENCE_LIKE.findall(text))
        if token not in known_references
    ]
    return problems
