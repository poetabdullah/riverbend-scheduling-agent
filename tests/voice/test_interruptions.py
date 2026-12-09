"""What an interruption means, from plain data (A-43, R-194 to R-200): no I/O, no models."""

from __future__ import annotations

import pytest

from riverbend.voice.interruptions import (
    Playback,
    ReplyKind,
    asks_for_repeat,
    classify_reply,
    is_backchannel,
    is_noise,
    looks_like_echo,
)


@pytest.mark.parametrize(
    "text",
    ["mm-hmm", "Mm hmm.", "uh-huh", "Uh huh!", "okay", "OK", "Okay.", "yeah", "Yeah, yeah", "right",
     "Right.", "sure", "I see", "got it", "alright", "all right", "yeah okay", "okay okay okay",
     "mhm", "hmm", "oh", "great"],
)  # fmt: skip
def test_a_short_acknowledgement_is_a_backchannel(text: str) -> None:
    assert is_backchannel(text)


@pytest.mark.parametrize(
    "text",
    ["yes", "no", "no thanks", "wait", "stop", "yeah but", "okay but what about Tuesday",
     "okay one two three four", "tuesday", "I need to change it", "what time", "", "   ", "..."],
)  # fmt: skip
def test_an_answer_a_question_or_anything_longer_is_not_a_backchannel(text: str) -> None:
    assert not is_backchannel(text)


@pytest.mark.parametrize("text", ["", "  ", "...", "?!", "123", "-"])
def test_text_with_no_letters_is_noise(text: str) -> None:
    assert is_noise(text)


@pytest.mark.parametrize("text", ["a", "Mm", "ok"])
def test_text_with_a_letter_is_not_noise(text: str) -> None:
    assert not is_noise(text)


SPOKEN = "I found these openings on Monday 14 December. Do any of those work for you?"


@pytest.mark.parametrize(
    "heard",
    [
        "I found these openings on Monday",
        "found these openings on monday 14 december do any",
        "Do any of those work for you",
        "i found these opening on monday 14 december",
    ],
)
def test_the_assistants_own_words_picked_up_by_the_microphone_are_an_echo(heard: str) -> None:
    assert looks_like_echo(heard, SPOKEN)


@pytest.mark.parametrize(
    "heard",
    ["wait I need a different day", "can you do Friday instead", "no that is wrong",
     "my name is Jordan Smith", "okay", "yes", "do any"],
)  # fmt: skip
def test_a_patient_speaking_is_not_an_echo_and_a_very_short_phrase_cannot_be_judged(
    heard: str,
) -> None:
    assert not looks_like_echo(heard, SPOKEN)


def test_nothing_spoken_means_nothing_to_echo() -> None:
    assert not looks_like_echo("I found these openings", "")


@pytest.mark.parametrize(
    ("text", "asks"),
    [("repeat that", True), ("say that again", True), ("what was it", True), ("pardon", True),
     ("yes please", False), ("thanks", False)],
)  # fmt: skip
def test_a_request_to_repeat_is_recognised(text: str, asks: bool) -> None:
    assert asks_for_repeat(text) is asks


def facts(**overrides: bool) -> dict[str, bool]:
    base = {"safety": False, "goodbye": False, "has_pending": False, "has_code": False}
    return base | overrides


@pytest.mark.parametrize(
    ("given", "kind"),
    [
        (facts(safety=True, goodbye=True, has_pending=True, has_code=True), ReplyKind.SAFETY),
        (facts(goodbye=True, has_pending=True, has_code=True), ReplyKind.GOODBYE),
        (facts(has_pending=True, has_code=True), ReplyKind.READ_BACK),
        (facts(has_code=True), ReplyKind.CODE),
        (facts(), ReplyKind.PLAIN),
    ],
)
def test_the_most_protected_kind_of_reply_wins(given: dict[str, bool], kind: ReplyKind) -> None:
    assert classify_reply(**given) is kind


def reply(*pieces: tuple[str, int, int], code: set[int] | None = None) -> Playback:
    """A reply of (sentence, audio ms, played ms) pieces, ids 1, 2, 3..."""
    playback = Playback()
    for number, (written, audio_ms, played_ms) in enumerate(pieces, start=1):
        playback.add(number, written, has_code=number in (code or set()))
        playback.finished(number, audio_ms, cancelled=False)
        playback.progress(number, played_ms)
    return playback


def test_what_was_heard_is_the_sentences_played_in_full_up_to_the_first_that_was_not() -> None:
    playback = reply(("One.", 1000, 1000), ("Two.", 1000, 400), ("Three.", 1000, 1000))
    assert playback.heard_text() == "One."  # three was played but two was cut: the gap ends it


def test_a_sentence_played_to_within_the_tolerance_of_its_end_counts() -> None:
    assert reply(("One.", 1000, 860)).heard_text() == "One."
    assert reply(("One.", 1000, 800)).heard_text() == ""


def test_nothing_played_means_nothing_heard() -> None:
    assert reply(("One.", 1000, 0), ("Two.", 1000, 0)).heard_text() == ""
    assert Playback().heard_text() == ""


def test_progress_only_moves_forward_and_unknown_segments_are_ignored() -> None:
    playback = reply(("One.", 1000, 500))
    playback.progress(1, 300)  # a late, older report
    playback.progress(99, 100)
    playback.finished(99, 100, cancelled=False)
    assert playback.segments[0].played_ms == 500


def test_a_read_back_is_heard_when_its_details_were_played_and_most_of_its_question() -> None:
    heard = reply(
        ("Details one.", 2000, 2000), ("Details two.", 2000, 2000), ("Shall I?", 1000, 700)
    )
    cut_early = reply(
        ("Details one.", 2000, 2000), ("Details two.", 2000, 900), ("Shall I?", 1000, 0)
    )
    cut_question = reply(("Details one.", 2000, 2000), ("Shall I?", 1000, 300))
    assert heard.read_back_heard()
    assert not cut_early.read_back_heard()
    assert not cut_question.read_back_heard()


def test_a_one_sentence_read_back_is_heard_only_if_most_of_it_played() -> None:
    assert reply(("Book it at nine, shall I?", 3000, 2000)).read_back_heard()
    assert not reply(("Book it at nine, shall I?", 3000, 1000)).read_back_heard()
    assert not Playback().read_back_heard()


def test_a_code_is_delivered_only_if_every_sentence_that_holds_it_played_in_full() -> None:
    whole = reply(
        ("Booked.", 800, 800), ("Your code is X.", 3000, 3000), ("Anything else?", 900, 0), code={2}
    )
    cut = reply(
        ("Booked.", 800, 800), ("Your code is X.", 3000, 2000), ("Anything else?", 900, 0), code={2}
    )
    assert whole.code_heard()
    assert not cut.code_heard()
    assert cut.code_text() == "Your code is X."
    assert not reply(("No code here.", 800, 800)).code_heard()


def test_the_spoken_text_is_the_whole_reply_in_order() -> None:
    assert reply(("One.", 10, 0), ("Two.", 10, 0)).spoken_text() == "One. Two."
