"""Turn detection (A-35, R-165): silence ends a turn, clicks are dropped, push to talk skips VAD."""

from __future__ import annotations

import pytest

from riverbend.voice.turns import (
    FRAME_MS,
    SpeechConfirmed,
    SpeechStarted,
    TurnConfig,
    TurnDetector,
    TurnDropped,
    TurnEnded,
    TurnEvent,
)
from tests.voice.fakes import silence_frame, speech_frame

CONFIG = TurnConfig(silence_ms=320, min_utterance_ms=96, max_utterance_ms=3200, pre_roll_ms=64)


def run(detector: TurnDetector, flags: str) -> list[TurnEvent]:
    """Feed one frame per character: 's' speech, '.' silence."""
    events: list[TurnEvent] = []
    for flag in flags:
        events += detector.feed(speech_frame() if flag == "s" else silence_frame(), flag == "s")
    return events


def test_a_turn_ends_after_the_configured_silence_and_not_before() -> None:
    detector = TurnDetector(CONFIG)
    assert run(detector, "sssss" + "." * 9) == [SpeechStarted()]  # 288 ms of silence: still going
    events = run(detector, ".")  # the tenth silent frame is 320 ms
    assert [type(event) for event in events] == [TurnEnded]


def test_the_audio_keeps_the_speech_and_only_a_short_tail_of_the_silence() -> None:
    detector = TurnDetector(CONFIG)
    events = run(detector, "sssss" + "." * 10)
    ended = next(event for event in events if isinstance(event, TurnEnded))
    kept = 5 + 200 // FRAME_MS
    assert ended.audio_ms == kept * FRAME_MS
    assert len(ended.audio) == kept * 1024


def test_a_pause_shorter_than_the_threshold_does_not_split_the_turn() -> None:
    detector = TurnDetector(CONFIG)
    events = run(detector, "sss" + "." * 5 + "sss" + "." * 10)
    assert sum(isinstance(event, TurnEnded) for event in events) == 1


def test_the_pre_roll_keeps_the_frames_before_the_first_speech() -> None:
    detector = TurnDetector(CONFIG)
    events = run(detector, "...." + "sssss" + "." * 10)
    ended = next(event for event in events if isinstance(event, TurnEnded))
    assert ended.audio_ms == (2 + 5 + 200 // FRAME_MS) * FRAME_MS  # 64 ms of pre-roll = 2 frames


def test_a_click_shorter_than_the_minimum_is_dropped() -> None:
    detector = TurnDetector(CONFIG)
    events = run(detector, "s" + "." * 10)
    assert events == [SpeechStarted(), TurnDropped("too_short")]


def test_a_very_long_turn_is_cut_at_the_maximum() -> None:
    detector = TurnDetector(CONFIG)
    events = run(detector, "s" * 100)
    assert any(isinstance(event, TurnEnded) for event in events)


def test_the_detector_starts_over_after_a_turn() -> None:
    detector = TurnDetector(CONFIG)
    first = run(detector, "sssss" + "." * 10)
    second = run(detector, "sssss" + "." * 10)
    assert [type(e) for e in first] == [type(e) for e in second] == [SpeechStarted, TurnEnded]


def test_push_to_talk_ends_on_release_and_ignores_the_voice_flags() -> None:
    detector = TurnDetector(CONFIG)
    detector.set_mode("ptt")
    assert run(detector, "sss" + "." * 12) == []  # not pressed: nothing is heard
    assert detector.press() == [SpeechStarted()]
    assert run(detector, "." * 12) == []  # a long silence does not end a held turn
    events = detector.release()
    assert len(events) == 1
    assert isinstance(events[0], TurnEnded)
    assert events[0].audio_ms == 12 * FRAME_MS


def test_a_tap_on_the_button_is_dropped_as_too_short() -> None:
    detector = TurnDetector(CONFIG)
    detector.set_mode("ptt")
    detector.press()
    run(detector, "..")
    assert detector.release() == [TurnDropped("too_short")]


def test_the_key_does_nothing_in_automatic_mode_and_release_without_press_does_nothing() -> None:
    detector = TurnDetector(CONFIG)
    assert detector.press() == []
    assert detector.release() == []
    detector.set_mode("ptt")
    assert detector.release() == []


def test_switching_mode_discards_half_heard_speech() -> None:
    detector = TurnDetector(CONFIG)
    run(detector, "sss")
    detector.set_mode("ptt")
    detector.set_mode("auto")
    assert run(detector, "." * 12) == []


@pytest.mark.parametrize(
    "bad",
    [{"silence_ms": 0}, {"min_utterance_ms": 0}, {"max_utterance_ms": 0}, {"pre_roll_ms": -1}],
)
def test_nonsense_thresholds_are_refused(bad: dict[str, int]) -> None:
    with pytest.raises(ValueError, match=r"threshold|pre-roll"):
        TurnConfig(**bad)


def test_the_minimum_utterance_boundary_is_exact() -> None:
    """96 ms is three frames: two voiced frames are dropped, three are kept."""
    assert run(TurnDetector(CONFIG), "ss" + "." * 10)[-1] == TurnDropped("too_short")
    assert isinstance(run(TurnDetector(CONFIG), "sss" + "." * 10)[-1], TurnEnded)


def test_the_default_minimum_of_500_ms_needs_sixteen_voiced_frames() -> None:
    fifteen = run(TurnDetector(), "s" * 15 + "." * 22)  # 480 ms
    sixteen = run(TurnDetector(), "s" * 16 + "." * 22)  # 512 ms
    assert fifteen[-1] == TurnDropped("too_short")
    assert isinstance(sixteen[-1], TurnEnded)


def test_the_maximum_cut_comes_at_exactly_the_configured_length() -> None:
    detector = TurnDetector(CONFIG)  # 3200 ms = 100 frames
    events = run(detector, "s" * 99)
    assert [type(e) for e in events] == [SpeechStarted, SpeechConfirmed]
    assert isinstance(run(detector, "s")[-1], TurnEnded)


def test_a_held_key_whose_release_never_arrives_is_cut_at_the_maximum() -> None:
    detector = TurnDetector(CONFIG)
    detector.set_mode("ptt")
    detector.press()
    events = run(detector, "." * 100)
    assert len(events) == 1
    assert isinstance(events[0], TurnEnded)
    assert events[0].audio_ms == 3200
    assert detector.release() == []  # the turn is over; a late key-up does nothing


def test_speech_is_confirmed_once_after_300_ms_and_not_before() -> None:
    detector = TurnDetector(TurnConfig(silence_ms=320, min_utterance_ms=96, barge_in_ms=300))
    assert run(detector, "s" * 9) == [SpeechStarted()]  # 288 ms: a cough, not yet speech
    assert run(detector, "s") == [SpeechConfirmed(320)]  # the tenth voiced frame
    assert run(detector, "s" * 5) == []  # said once per utterance


def test_a_click_is_never_confirmed_and_the_next_utterance_is_confirmed_again() -> None:
    detector = TurnDetector(TurnConfig(silence_ms=320, min_utterance_ms=96, barge_in_ms=300))
    events = run(detector, "ss" + "." * 10)
    assert SpeechConfirmed(64) not in events
    assert not any(isinstance(event, SpeechConfirmed) for event in events)
    again = run(detector, "s" * 10 + "." * 10)
    assert [e for e in again if isinstance(e, SpeechConfirmed)] == [SpeechConfirmed(320)]


def test_the_confirmation_length_is_configurable_and_push_to_talk_never_confirms() -> None:
    detector = TurnDetector(TurnConfig(silence_ms=320, min_utterance_ms=96, barge_in_ms=64))
    assert run(detector, "ss") == [SpeechStarted(), SpeechConfirmed(64)]
    held = TurnDetector(TurnConfig(barge_in_ms=64))
    held.set_mode("ptt")
    held.press()
    assert run(held, "ssss") == []


def test_a_confirmation_length_below_one_is_refused() -> None:
    with pytest.raises(ValueError, match="threshold"):
        TurnConfig(barge_in_ms=0)


def test_a_cut_utterance_is_reported_as_long_as_the_limit_so_the_session_can_tell_it_was_cut() -> (
    None
):
    """The session decides "cut at the limit" from `audio_ms >= max_utterance_ms` (R-179)."""
    automatic = TurnDetector(CONFIG)
    ended = [e for e in run(automatic, "s" * 100) if isinstance(e, TurnEnded)]
    assert len(ended) == 1
    assert ended[0].audio_ms >= CONFIG.max_utterance_ms
    held = TurnDetector(CONFIG)
    held.set_mode("ptt")
    held.press()
    ended = [e for e in run(held, "." * 100) if isinstance(e, TurnEnded)]
    assert ended[0].audio_ms >= CONFIG.max_utterance_ms
