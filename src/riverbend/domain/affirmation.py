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


def _normalise(text: str) -> str:
    text = text.casefold().replace("\u2019", "'")
    text = re.sub(r"[.,!;:]", " ", text)
    return " ".join(text.split())


def _only_allowed_phrases(text: str) -> bool:
    """True if `text` is made up entirely of allowlisted phrases ("yes go ahead")."""
    remaining = text
    while remaining:
        for phrase in ALLOWED_PHRASES:
            if remaining == phrase or remaining.startswith(phrase + " "):
                remaining = remaining[len(phrase) :].lstrip()
                break
        else:
            return False
    return True


def is_explicit_affirmation(text: str) -> bool:
    normalised = _normalise(text)
    if not normalised or "?" in normalised:
        return False
    if CHANGE_WORDS & set(normalised.split()) or _NEW_DATE_OR_TIME.search(normalised):
        return False
    return _only_allowed_phrases(normalised)
