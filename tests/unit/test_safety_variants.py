"""Emergency and self-harm wording after typing slips and mishearings (R-183, R-204, R-205)."""

import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

from riverbend.agent.safety import (
    FUZZY_KEY_WORDS,
    PROTECTED_WORDS,
    SafetyKind,
    check_safety,
    normalise,
)
from riverbend.voice.lifecycle import Utterance, classify

# The patterns as they were before the normalising layer, frozen here so that changing the live
# ones cannot quietly narrow what was caught (R-205).
LEGACY_EMERGENCY = re.compile(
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
LEGACY_SELF_HARM = re.compile(
    r"suicid|kill myself|end my life|end it all|ending it all|want to die|hurt myself"
    r"|self[- ]?harm|(?:don'?t|do not) want to (?:live|be alive|be here)|better off dead"
    r"|take my own life"
)


def legacy(text: str) -> SafetyKind | None:
    folded = text.casefold().replace("\u2019", "'")
    if LEGACY_SELF_HARM.search(folded):
        return SafetyKind.SELF_HARM
    if LEGACY_EMERGENCY.search(folded):
        return SafetyKind.EMERGENCY
    return None


EMERGENCY_VARIANTS = [
    # breathing, with and without apostrophes, the final e, and spacing
    "cant breath", "I cant breath", "I CANT BREATH!!", "can't breath", "cannot breath",
    "can not breath", "can not breathe", "cant breathe", "i cant breathee",
    "unable to breath", "short of breath", "im short of breath", "I'm choking", "hes choking",
    "she's choking", "brething is hard, trouble breething", "trouble brething",
    # chest
    "chest paen", "chest pane", "chest payn", "chest pian", "chesst pain", "chest pains",
    "chest hurts", "my chest hurts", "my chest hurts a lot", "my chest is hurting",
    "chest ache", "chest aching", "chest-pain", "CHEST, PAIN",
    "chesst tightness",
    # heart
    "heart a tack", "I think it is a heart a tack", "hart attack", "hart a tack", "heartattack",
    "heart attak", "heart atack", "heart attacck", "heart  attack", "he's having a heart attak",
    # others, one slip each
    "he is unconsious", "she is unconcious", "unresponsiv", "he was unrespnsive",
    "he is having a strok", "possible stroek", "signs of a stroke", "having a strooke",
    "he is having a seizur", "she had a siezure", "he is having a seizzure",
    "he took an overdoze", "an overdoes", "I need an ambulanse",
    "anaphylaxsis", "anaphylaxis",
    "my son was poisonned", "she is poisoining",
    "he is convulsin", "she is convulsion",
    "he is stopped breathing", "my dad is not breathing",
]  # fmt: skip

SELF_HARM_VARIANTS = [
    "suiside", "sucide", "suicied", "I am thinking about suiside", "suicidel", "suicide",
    "I want to kil myself", "kill my self", "I want to hurt my self", "i wanna die",
    "I wanna die.", "I dont want to live", "I DON\u2019T WANT TO BE HERE", "end my own life",
    "thinking about sucide again", "self harm", "selfharm", "thoughts of suisidal",
]  # fmt: skip


@pytest.mark.parametrize("text", EMERGENCY_VARIANTS)
def test_an_emergency_wording_with_a_slip_is_caught(text: str) -> None:
    assert check_safety(text) is SafetyKind.EMERGENCY, normalise(text)


@pytest.mark.parametrize("text", SELF_HARM_VARIANTS)
def test_a_self_harm_wording_with_a_slip_is_caught(text: str) -> None:
    assert check_safety(text) is SafetyKind.SELF_HARM, normalise(text)


def test_there_are_at_least_forty_positive_variants() -> None:
    assert len(EMERGENCY_VARIANTS) + len(SELF_HARM_VARIANTS) >= 40


@pytest.mark.parametrize(
    "text",
    [
        "my bill is paid", "I paid the bill", "the breath test result", "stroke of luck",
        "chestnut", "heartburn medicine question", "I play chess on Tuesdays",
        "a chest of drawers", "a cheat sheet for the forms", "the breach of contract",
        "he took a different stroke at the problem", "I need to lose some weight",
        "a strike at the plant, possible strike next week", "he is cooking dinner",
        "it was stated in the letter", "an overdone steak", "a wreath for the door",
        "the breadth of the coverage", "I have trouble breastfeeding", "my hearing aid",
        "a chest x-ray please", "the heart clinic", "pain management follow-up",
        "I need a sick note, my back hurts", "a pane of glass", "attack of the clones",
        "the heart is on the left", "my paid time off", "stable chess player",
        "he is stating the facts", "I want to dye my hair", "my cousin wants to live nearby",
        "what is the breath-holding policy at the pool", "the unresponsible tenant",
        "an ambulatory care visit", "seizure medication refill",
        "I need a refill, my chest cold is better",
    ],
)  # fmt: skip
def test_ordinary_words_close_to_a_key_word_are_not_flagged(text: str) -> None:
    assert check_safety(text) is None, normalise(text)


def test_there_are_at_least_fifteen_negatives() -> None:
    assert len(PROTECTED_WORDS) >= 15


@pytest.mark.parametrize("word", sorted(PROTECTED_WORDS))
def test_a_protected_word_is_left_as_it_is_in_the_words_it_would_matter_for(word: str) -> None:
    for frame in ("possible {}", "having a {}", "he is {}", "a severe {}", "the {} test"):
        text = frame.format(word)
        if legacy(text) is None:  # "possible stroker" was caught before, and still is
            assert check_safety(text) is None, text


def test_key_words_are_five_letters_or_more() -> None:
    assert all(len(word) >= 5 for word in FUZZY_KEY_WORDS)


def test_a_protected_word_is_not_itself_a_key_word() -> None:
    assert not set(PROTECTED_WORDS) & set(FUZZY_KEY_WORDS)


def test_a_key_word_of_four_letters_is_not_corrected() -> None:
    assert normalise("chest pian") == "chest pian"  # "pian" is matched only as a named phrase
    assert check_safety("chest pen") is None
    assert check_safety("chest paid") is None


def test_normalising_drops_punctuation_and_squeezes_letters() -> None:
    assert normalise("I CAN\u2019T  breathe!!") == "i cant breathe"
    assert normalise("Chesst-pain") == "chest pain"
    assert normalise("") == ""


@pytest.mark.parametrize(
    "text",
    [
        "cant breath, bye", "chest paen, that's all", "suiside, shut up",
        "I am having a heart a tack you stupid bot", "my chest hurts. goodbye",
    ],
)  # fmt: skip
def test_a_variant_wins_over_a_goodbye_or_abuse_in_a_voice_utterance(text: str) -> None:
    assert classify(text) is Utterance.EMERGENCY


# R-205: nothing the earlier patterns caught is lost, and the answer does not change.
LEGACY_PHRASES = [
    "chest pain", "chest pressure", "chest tightness", "heart attack", "I can't breathe",
    "can\u2019t breathe", "cannot breathe", "can not breathe", "unable to breathe",
    "trouble breathing",
    "hard to breathe", "shortness of breath", "gasping", "not breathing", "stopped breathing",
    "can't catch my breath", "having a stroke", "possible stroke", "signs of stroke",
    "face droop", "slurred speech", "unconscious", "unresponsive", "passed out", "collapsed",
    "just fainted", "having a seizure", "seizing", "convulsing", "overdose", "poisoned",
    "swallowed bleach", "is choking", "choking on", "severe bleeding", "heavy bleeding",
    "bleeding heavily", "won't stop bleeding", "anaphylaxis", "severe allergic",
    "allergic reaction with swelling", "calling 911", "need an ambulance", "gunshot", "stabbed",
    "coughing blood", "suicide", "kill myself", "end my life", "end it all", "want to die",
    "hurt myself", "self-harm", "don't want to live", "do not want to be here", "better off dead",
    "take my own life",
]  # fmt: skip
NOISE = [
    "book",
    "a",
    "Tuesday",
    "my",
    "the",
    "follow-up",
    "please",
    "bill",
    "paid",
    "stroke",
    ".",
    ",",
    "!",
]


@pytest.mark.parametrize("phrase", LEGACY_PHRASES)
def test_every_phrase_the_earlier_patterns_caught_gives_the_same_answer(phrase: str) -> None:
    assert legacy(phrase) is not None
    assert check_safety(phrase) is legacy(phrase)


@given(
    before=st.lists(st.sampled_from(NOISE), max_size=4),
    phrase=st.sampled_from(LEGACY_PHRASES),
    after=st.lists(st.sampled_from(NOISE), max_size=4),
    shout=st.booleans(),
)
def test_property_what_the_earlier_patterns_matched_is_still_matched(
    before: list[str], phrase: str, after: list[str], shout: bool
) -> None:
    text = " ".join([*before, phrase, *after])
    text = text.upper() if shout else text
    assert legacy(text) is not None
    assert check_safety(text) is legacy(text)


@given(st.text(max_size=200))
def test_property_any_text_the_earlier_patterns_matched_is_still_matched(text: str) -> None:
    expected = legacy(text)
    if expected is not None:
        assert check_safety(text) is expected


@given(st.text(max_size=200))
def test_property_checking_never_fails_and_answers_with_a_known_kind(text: str) -> None:
    assert check_safety(text) in {None, SafetyKind.EMERGENCY, SafetyKind.SELF_HARM}
