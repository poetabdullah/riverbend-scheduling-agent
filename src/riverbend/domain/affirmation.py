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
    "okay",
    "alright",
    "all right",
    "right",  # how the recogniser writes "that's right" (A-38); "right now" fails the rest check
    "please do",
)
# "please" may stand in front of these ("please go ahead"). It is not allowed in front of
# "correct" or "confirm", which are also verbs: "please correct that" asks for a change.
POLITE_BEFORE = frozenset({"go ahead"})
POLITE_PREFIX = "please "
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


# After a clear yes a patient may add polite words ("yes, thanks", "yes do it") or restate the
# action ("yes, please cancel it"). Nothing else may follow: a dangling "okay, for" or "ok for now"
# is a cut-off or a hedge, and the next words would arrive as the next turn.
POLITE_TAILS = ("please", "thanks", "thank you", "do it")
OBJECTS = ("it", "that", "this")
ACTION_VERBS = {
    "booking": frozenset({"book", "schedule"}),
    "cancellation": frozenset({"cancel"}),
    "reschedule": frozenset({"reschedule", "move"}),
    "confirmation": frozenset({"confirm"}),
}
MAX_RESTATEMENT_WORDS = 4


def _normalise(text: str) -> str:
    text = text.casefold().replace("\u2019", "'")
    text = re.sub(r"(?<=\b[a-z])\.(?=[a-z]\b)", "", text)  # "o.k." -> "ok."
    text = re.sub(r"[.,!;:\u2026\u2014\u2013\"\u201c\u201d()]", " ", text)
    text = re.sub(r"\s-+\s", " ", text)  # a spaced hyphen is a dash; "uh-huh" keeps its own
    return " ".join(text.split())


def _strip_phrase(text: str, *, only: frozenset[str] | None = None) -> tuple[str, str] | None:
    """The allowlisted phrase that opens `text` and what follows it, or None."""
    for phrase in ALLOWED_PHRASES:
        if only is not None and phrase not in only:
            continue
        if text == phrase or text.startswith(phrase + " "):
            return phrase, text[len(phrase) :].lstrip()
    return None


def _split_leading_phrases(text: str) -> tuple[int, str, str]:
    """How many allowlisted phrases open `text`, what is left, and the last phrase matched.

    A polite "please" in front of "go ahead" is skipped; "please do" is itself a phrase and is
    tried first."""
    remaining, count, last = text, 0, ""
    while remaining:
        found = _strip_phrase(remaining)
        if found is None and remaining.startswith(POLITE_PREFIX):
            found = _strip_phrase(
                remaining.removeprefix(POLITE_PREFIX).lstrip(), only=POLITE_BEFORE
            )
        if found is None:
            break
        last, remaining = found
        count += 1
    return count, remaining, last


def _rest_is_polite_or_restates(rest: str, action: str | None, last_phrase: str) -> bool:
    """True if `rest` is only polite words, optionally the pending action's verb and its object."""
    if not rest:
        return True
    if len(rest.split()) > MAX_RESTATEMENT_WORDS:
        return False
    tail = "(?:" + "|".join(POLITE_TAILS) + ")"
    politely = f"(?:{tail}(?: |$))*"
    restatement = ""
    verbs = ACTION_VERBS.get(action or "", frozenset())
    if verbs:
        objects = "(?:" + "|".join(OBJECTS) + ")"
        if last_phrase in verbs:  # "yes confirm it": the verb was already matched as a phrase
            restatement = f"(?:{objects}(?: for me)?(?: |$))?"
        else:
            verb = "(?:" + "|".join(sorted(verbs)) + ")"
            restatement = f"(?:{verb}(?: {objects})?(?: for me)?(?: |$))?"
    return re.fullmatch(politely + restatement + politely, rest) is not None


def is_explicit_affirmation(text: str, action: str | None = None) -> bool:
    """True only for a clear yes, optionally restating `action` (booking, cancellation, ...)."""
    normalised = _normalise(text)
    if not normalised or "?" in normalised:
        return False
    if CHANGE_WORDS & set(normalised.split()) or _NEW_DATE_OR_TIME.search(normalised):
        return False
    count, rest, last = _split_leading_phrases(normalised)
    return count > 0 and _rest_is_polite_or_restates(rest, action, last)
