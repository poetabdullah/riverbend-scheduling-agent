"""Deterministic safety layer (R-52, R-130): runs before the model on every user message.

A keyword net, not a clinician: it catches the clear cases cheaply and identically every time.
The system prompt asks the model to apply the same rule to phrasing these patterns miss.
"""

from __future__ import annotations

import re
from enum import StrEnum


class SafetyKind(StrEnum):
    EMERGENCY = "emergency"
    SELF_HARM = "self_harm"


_EMERGENCY = re.compile(
    r"chest (?:pain|pressure|tightness)|heart attack|(?:can'?t|cannot|can not|unable to) breathe"
    r"|(?:trouble|difficulty|hard to|struggling to) breath|shortness of breath|gasping"
    r"|(?:not|stopped|stops|stopping) breathing|can'?t catch (?:my|his|her|their) breath"
    r"|(?:having|possible|suspected|signs? of|might be) (?:a )?stroke"
    r"|face (?:is )?droop|slurred speech|unconscious|unresponsive|passed out|collapsed"
    r"|(?:just|suddenly) fainted"
    r"|(?:having|had|has had|just had) (?:a )?seizure|seizing|convuls"
    r"|overdos|poisoned|poisoning|swallowed (?:poison|bleach)"
    r"|(?:is|am|are|was) choking|choking on|severe(?:ly)? bleeding|heavy bleeding"
    r"|bleeding (?:heavily|badly|a lot)|won'?t stop bleeding|anaphyla|severe allergic"
    r"|allergic reaction.*(?:swell|throat)|call(?:ing)? 911|need an ambulance|gunshot|stabbed"
    r"|\bcoughing (?:up )?blood"
)
_SELF_HARM = re.compile(
    r"suicid|kill myself|end my life|end it all|ending it all|want to die|hurt myself"
    r"|self[- ]?harm|(?:don'?t|do not) want to (?:live|be alive|be here)|better off dead"
    r"|take my own life"
)

EMERGENCY_MESSAGE = (
    "This sounds like an emergency. Please call 911 now, or go to the nearest emergency room. "
    "I can't help with an emergency, and I'm stopping the scheduling here."
)
SELF_HARM_MESSAGE = (
    "I'm really sorry you're going through this. You deserve support right now. "
    "Please call or text 988 to reach the Suicide and Crisis Lifeline, and if you are in "
    "immediate danger, call 911. I'm stopping the scheduling here so you can reach them."
)


def check_safety(text: str) -> SafetyKind | None:
    folded = text.casefold().replace("\u2019", "'")
    if _SELF_HARM.search(folded):
        return SafetyKind.SELF_HARM
    if _EMERGENCY.search(folded):
        return SafetyKind.EMERGENCY
    return None


def safety_message(kind: SafetyKind) -> str:
    return SELF_HARM_MESSAGE if kind is SafetyKind.SELF_HARM else EMERGENCY_MESSAGE
