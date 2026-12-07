"""is_explicit_affirmation (R-31, R-106): deliberately conservative, and code rather than the model.

A false yes books or cancels the wrong thing; a false no costs one more question (A-04).
"""

from __future__ import annotations

import re

ALLOWED_PHRASES = (
    "yes",
    "yeah",
    "yep",
    "correct",
    "confirm",
    "that's right",
    "go ahead",
    "sure",
    "ok",
    "please do",
)
CHANGE_WORDS = frozenset(
    {
        "no",
        "nope",
        "not",
        "don't",
        "dont",
        "but",
        "wait",
        "actually",
        "change",
        "instead",
        "different",
        "however",
        "except",
        "unless",
        "maybe",
        "hold",
        "stop",
    }
)
_NEW_DATE_OR_TIME = re.compile(
    r"\d|\b(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\b|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b"
    r"|\b(?:today|tomorrow|tonight|morning|afternoon|evening|noon|next|week)\b"
)


# After a clear yes a patient often restates the action ("yes, please cancel it"). That is still
# an explicit yes if the extra words are only filler and the verb that matches what was read back.
FILLER = frozenset(
    {"please", "it", "that", "this", "thanks", "thank", "you", "now", "do", "for", "me"}
)
ACTION_VERBS = {
    "booking": frozenset({"book", "schedule"}),
    "cancellation": frozenset({"cancel"}),
    "reschedule": frozenset({"reschedule", "move"}),
    "confirmation": frozenset({"confirm"}),
}
MAX_RESTATEMENT_WORDS = 4


def _normalise(text: str) -> str:
    text = text.casefold().replace("\u2019", "'")
    text = re.sub(r"[.,!;:]", " ", text)
    return " ".join(text.split())


def _split_leading_phrases(text: str) -> tuple[int, str]:
    """How many allowlisted phrases open `text`, and what is left after them."""
    remaining, count = text, 0
    while remaining:
        for phrase in ALLOWED_PHRASES:
            if remaining == phrase or remaining.startswith(phrase + " "):
                remaining = remaining[len(phrase) :].lstrip()
                count += 1
                break
        else:
            break
    return count, remaining


def is_explicit_affirmation(text: str, action: str | None = None) -> bool:
    """True only for a clear yes, optionally restating `action` (booking, cancellation, ...)."""
    normalised = _normalise(text)
    if not normalised or "?" in normalised:
        return False
    if CHANGE_WORDS & set(normalised.split()) or _NEW_DATE_OR_TIME.search(normalised):
        return False
    count, rest = _split_leading_phrases(normalised)
    if count == 0:
        return False
    words = rest.split()
    allowed = FILLER | ACTION_VERBS.get(action or "", frozenset())
    return len(words) <= MAX_RESTATEMENT_WORDS and all(word in allowed for word in words)
