"""Fake speech engines and audio frames: deterministic, no models, no audio device."""

from __future__ import annotations

import threading
from collections.abc import Callable

import numpy as np

from riverbend.voice.turns import FRAME_SAMPLES

FRAME_BYTES = FRAME_SAMPLES * 2


def speech_frame() -> bytes:
    return np.full(FRAME_SAMPLES, 1000, dtype="<i2").tobytes()


def silence_frame() -> bytes:
    return bytes(FRAME_BYTES)


class FakeVad:
    """Any non-zero sample counts as speech."""

    def is_speech(self, frame: bytes) -> bool:
        return any(frame)

    def reset(self) -> None:
        pass


class FakeStt:
    name = "fake-stt"

    def __init__(self, texts: list[str] | None = None) -> None:
        self.texts = list(texts or [])
        self.heard: list[int] = []  # the length in bytes of each utterance transcribed
        self.confidence = 1.0

    def transcribe(self, pcm: bytes) -> str:
        self.heard.append(len(pcm))
        if "fail" in self.texts[:1]:
            raise RuntimeError("the recognizer failed")
        text = self.texts.pop(0) if self.texts else ""
        self.confidence = 1.0
        if text.startswith("~"):  # "~0.3|words": heard with that confidence
            level, _, text = text[1:].partition("|")
            self.confidence = float(level)
        return text


class FakeTts:
    """Says each word as a piece of audio. `hold` lets a test stop it after the first piece
    (while the worker is "speaking") and release it later; a piece the loop refuses ends it."""

    name = "fake-tts"
    sample_rate = 24_000

    def __init__(self, bytes_per_word: int = 480, hold: threading.Event | None = None) -> None:
        self.bytes_per_word = bytes_per_word
        self.hold = hold
        self.spoken: list[str] = []
        self.stopped: list[str] = []  # texts whose synthesis was cut off by a cancel
        self.started = threading.Event()

    def synthesize(self, text: str, on_audio: Callable[[bytes], bool]) -> None:
        if "explode" in text:
            raise RuntimeError("the synthesizer failed")
        self.started.set()
        for number, _word in enumerate(text.split()):
            if not on_audio(b"\x01\x00" * (self.bytes_per_word // 2)):
                self.stopped.append(text)
                return
            if number == 0 and self.hold is not None:
                self.hold.wait(10)
        self.spoken.append(text)
