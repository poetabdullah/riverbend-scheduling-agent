"""Deterministic safety layer (R-52, R-130, R-183): runs before the model on every user message.

A keyword net, not a clinician: it catches the clear cases cheaply and identically every time.
The system prompt asks the model to apply the same rule to phrasing these patterns miss.

Two passes. The first applies the patterns to the text as written. The second (A-45) applies them
again to the text after it is normalised for typing slips and speech-to-text mishearings: lower
case, punctuation and apostrophes dropped, repeated letters squeezed, a named list of misspelt and
misheard phrases, and edit distance one on the named key words of five letters or more. The second
pass can only add matches, so anything the first pass catches is still caught. Voice and text both
reach it through `check_safety`.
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


# Key words that may be one edit away from what was typed or heard (A-45). Each has five letters
# or more, and none has a common English word one edit away that could appear in ordinary
# scheduling talk: "stabbed" (stated), "choking" (cooking), "bleeding" (bedding, blessing) and the
# like are left out, and stay exact.
FUZZY_KEY_WORDS = (
    "chest", "breath", "breathe", "breathing", "stroke", "suicide", "suicidal", "overdose",
    "unconscious", "unresponsive", "seizure", "ambulance", "anaphylaxis", "convulsion",
    "poisoned", "poisoning",
)  # fmt: skip
# Whole words that are one edit from a key word and are not a slip for it: never corrected.
PROTECTED_WORDS = frozenset({
    "breach", "breadth", "breathed", "breather", "breathy", "wreath", "wreathe",
    "cheat", "cheese", "cheesy", "chert", "chess", "chesty", "crest",
    "strike", "strode", "strove", "stroker", "stroky", "strake",
    "overdone", "overdome", "overloose", "ambulancer", "poisonweed",
})  # fmt: skip
# Words that are corrected when letters are repeated ("chesst", "paain") but never by edit distance.
SQUEEZE_ONLY_WORDS = ("heart", "attack", "pain", "pressure", "tightness", "myself")
# Named misspellings and mishearings, as phrases over the normalised words. Case, punctuation and
# repeated letters are already gone when these are matched.
EMERGENCY_VARIANTS = (
    "cant breath", "cannot breath", "can not breath", "cant breathing", "unable to breath",
    "short of breath",
    "chest paen", "chest payn", "chest pian", "chest pane", "chest paine", "chest pains",
    "chest hurt", "chest hurts", "chest hurting", "chest is hurting", "chest is aching",
    "chest ache", "chest aches", "chest aching",
    "heart a tack", "heart a tak", "hart attack", "hart a tack", "heart attak", "heart atak",
    "heart attac", "heartattack", "hart atack",
    "hes choking", "shes choking", "im choking", "theyre choking", "youre choking",
)  # fmt: skip
SELF_HARM_VARIANTS = (
    "kil myself", "kill my self", "kil my self", "hurt my self", "wanna die", "end my own life",
    "dont want to be alive", "dont wanna live",
)  # fmt: skip


def _variants(phrases: tuple[str, ...]) -> re.Pattern[str]:
    return re.compile(r"\b(?:" + "|".join(re.escape(p) for p in phrases) + r")\b")


_EMERGENCY_VARIANTS = _variants(EMERGENCY_VARIANTS)
_SELF_HARM_VARIANTS = _variants(SELF_HARM_VARIANTS)


def _squeeze(word: str) -> str:
    """Repeated letters collapse to one: "chesst" and "chest" both become "chest"."""
    return re.sub(r"(.)\1+", r"\1", word)


def _within_one_edit(a: str, b: str) -> bool:
    """One substitution, insertion, deletion or swap of two neighbouring letters."""
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = [i for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y]
        if len(diff) < 2:
            return True
        i, j = diff[0], diff[-1]
        return len(diff) == 2 and j == i + 1 and a[i] == b[j] and a[j] == b[i]
    shorter, longer = sorted((a, b), key=len)
    i = next((n for n, ch in enumerate(shorter) if ch != longer[n]), len(shorter))
    return shorter[i:] == longer[i + 1 :]


_SQUEEZED = {_squeeze(w): w for w in (*FUZZY_KEY_WORDS, *SQUEEZE_ONLY_WORDS)}
_FUZZY = tuple((_squeeze(w), w) for w in FUZZY_KEY_WORDS)


def _canonical(token: str) -> str:
    """The key word this token is a slip for, else the token as it was."""
    if token in PROTECTED_WORDS:
        return token
    squeezed = _squeeze(token)
    if squeezed in _SQUEEZED:
        return _SQUEEZED[squeezed]
    if len(token) >= 5:
        for key_squeezed, key in _FUZZY:
            if len(key_squeezed) >= 5 and _within_one_edit(squeezed, key_squeezed):
                return key
    return token


def normalise(text: str) -> str:
    """Lower case, no punctuation or apostrophes, key words corrected (A-45)."""
    plain = re.sub(r"[^a-z0-9]+", " ", re.sub(r"['\u2019]", "", text.casefold()))
    return " ".join(_canonical(token) for token in plain.split())


def check_safety(text: str) -> SafetyKind | None:
    folded = text.casefold().replace("\u2019", "'")
    if _SELF_HARM.search(folded):
        return SafetyKind.SELF_HARM
    if _EMERGENCY.search(folded):
        return SafetyKind.EMERGENCY
    normalised = normalise(text)
    if _SELF_HARM.search(normalised) or _SELF_HARM_VARIANTS.search(normalised):
        return SafetyKind.SELF_HARM
    if _EMERGENCY.search(normalised) or _EMERGENCY_VARIANTS.search(normalised):
        return SafetyKind.EMERGENCY
    return None


def safety_message(kind: SafetyKind) -> str:
    return SELF_HARM_MESSAGE if kind is SafetyKind.SELF_HARM else EMERGENCY_MESSAGE
