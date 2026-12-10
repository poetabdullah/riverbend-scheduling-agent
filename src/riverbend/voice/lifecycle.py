"""How a call ends and what the voice layer says without the model (A-39, A-44, R-176 to R-179).

Pure functions and fixed lines. A closing phrase, abuse and silence are decided here from the
patient's words alone, so none of them needs a model call and the frozen prompt stays as it is
(R-150). The session applies the decision.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Final

from riverbend.agent.safety import check_safety

# ----- the fixed lines (every one is spoken, so none may hold a digit or an unusual word) -----
GOODBYE: Final = "Thank you for calling. Goodbye."
ABUSE_WARNING: Final = (
    "I want to help, but I can't carry on if the language stays like this. "
    "How can I help you today?"
)
ABUSE_CLOSING: Final = (
    "I'm going to end this call now. Please call back when you need help. Goodbye."
)
REPROMPT: Final = "Are you still there? Take your time, I'm listening."
SILENCE_GOODBYE: Final = (
    "I haven't heard anything, so I'll end the call now. Please call back whenever you're ready. "
    "Goodbye."
)
TOO_LONG: Final = (
    "That was a lot for me to take in at once. Could you say it again, a little more briefly?"
)
# The speech worker died during the call (A-46, R-206, R-207). The first is said once when the
# worker is back, with "ask again" when the patient's words were lost; the last is only shown, as
# there is no voice left to say it.
WORKER_RESTARTED: Final = "Sorry, I had a brief problem with my voice."
ASK_AGAIN: Final = "Please tell me again what you need."
WORKER_GAVE_UP: Final = (
    "I'm sorry, my voice has stopped working again, so I have to end this call. "
    "Please call back in a moment. Goodbye."
)
FIXED_LINES: Final = (
    GOODBYE, ABUSE_WARNING, ABUSE_CLOSING, REPROMPT, SILENCE_GOODBYE, TOO_LONG,
    WORKER_RESTARTED, ASK_AGAIN, WORKER_GAVE_UP,
)  # fmt: skip

REPROMPT_AFTER_SECONDS: Final = 8.0
HANG_UP_AFTER_SECONDS: Final = 20.0  # after the reprompt has played


class Utterance(StrEnum):
    """What a patient turn is, before the model sees it."""

    EMERGENCY = "emergency"  # answered first, by the agent's safety check (R-183)
    ABUSE = "abuse"
    CLOSING = "closing"
    ORDINARY = "ordinary"


def _words(text: str) -> str:
    """Lower case, apostrophes dropped, anything else that is not a letter or digit a space."""
    plain = text.casefold().replace("'", "").replace("\N{RIGHT SINGLE QUOTATION MARK}", "")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plain).split())


# ----- closing phrases ------------------------------------------------------------------------
# A-44 lists these; `tests/voice/test_lifecycle.py` fails if the two drift apart.
CLOSING_PHRASES: Final = (
    "bye", "bye bye", "goodbye", "good bye", "that is all", "thats all", "that will be all",
    "thatll be all", "i am done", "im done", "we are done", "were done", "hang up",
    "drop the call", "end the call",
)  # fmt: skip
# Small words that may come before or after a closing phrase without making it a request.
SMALL_WORDS: Final = (
    "okay", "ok", "no", "yes", "yeah", "thanks", "thank you", "now", "for now", "then", "please",
    "alright", "well",
)  # fmt: skip
_CLOSING: Final = frozenset(CLOSING_PHRASES)


def _strip_small(words: str) -> str:
    changed = True
    while changed and words:
        changed = False
        for small in sorted(SMALL_WORDS, key=len, reverse=True):  # "for now" before "now"
            if words == small:
                return ""
            if words.startswith(small + " "):
                words, changed = words[len(small) + 1 :], True
            elif words.endswith(" " + small):
                words, changed = words[: -len(small) - 1], True
    return words


def is_closing_phrase(text: str) -> bool:
    """The whole utterance is a goodbye (A-44): a bare "no thanks" is not, it may answer a
    question that is still open, and a longer sentence that holds the words is a request."""
    return _strip_small(_words(text)) in _CLOSING


# ----- abuse ----------------------------------------------------------------------------------
# Language aimed at the assistant and nothing else (A-44). A-44 lists these words as well.
ABUSE_PHRASES: Final = (
    "fuck you", "fuck off", "screw you", "go to hell", "shut the fuck up", "asshole", "arsehole",
    "motherfucker", "piece of shit", "piece of crap", "piece of junk", "piece of garbage",
    "dumbass", "jackass",
)  # fmt: skip
INSULT_NOUNS: Final = ("idiot", "moron", "bitch", "bastard", "jerk", "loser")
INSULT_ADJECTIVES: Final = ("stupid", "useless", "worthless", "pathetic")
INSULT_ONLY_AFTER_ARE: Final = ("dumb",)  # "you dumb" could be "can you dumb it down"
AIMED_AT: Final = ("bot", "robot", "assistant")  # "stupid bot"; not computer, system or thing


def _any(words: tuple[str, ...]) -> str:
    return "(?:" + "|".join(words) + ")"


_MODIFIERS: Final = r"(?:(?:so|such|a|an|really|totally|fucking|damn|damned|just)\s+)*"
_ABUSE: Final = re.compile(
    rf"\b{_any(ABUSE_PHRASES)}\b"
    # "shut up" is abuse only when said to someone, not about a dog
    r"|(?:^|\b(?:you|just|please)\s+)shut up\b"
    # "you" and an insult: you stupid, you're useless, you are such a fucking idiot
    rf"|\b(?:you|youre|you are)\s+{_MODIFIERS}{_any(INSULT_NOUNS + INSULT_ADJECTIVES)}\b"
    rf"|\b(?:youre|you are)\s+{_MODIFIERS}{_any(INSULT_ONLY_AFTER_ARE)}\b"
    # an insult at the assistant itself: stupid bot, fucking robot
    rf"|\b(?:{_any(INSULT_NOUNS + INSULT_ADJECTIVES + INSULT_ONLY_AFTER_ARE)}|fucking)\s+"
    rf"{_any(AIMED_AT)}\b"
)


def is_abusive(text: str) -> bool:
    """Language aimed at the assistant (A-44). A rude word on its own, an insult at oneself, at a
    thing or at a situation, and a person's name do not count."""
    return _ABUSE.search(_words(text)) is not None


def classify(text: str) -> Utterance:
    """An emergency is answered first and the rest of that utterance is left alone, so a patient
    in distress is never hung up on or counted as abusive."""
    if check_safety(text) is not None:
        return Utterance.EMERGENCY
    if is_abusive(text):
        return Utterance.ABUSE
    if is_closing_phrase(text):
        return Utterance.CLOSING
    return Utterance.ORDINARY
