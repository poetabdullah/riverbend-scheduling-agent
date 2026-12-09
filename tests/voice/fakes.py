"""Fake speech engines and audio frames: deterministic, no models, no audio device."""

from __future__ import annotations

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

    def transcribe(self, pcm: bytes) -> str:
        self.heard.append(len(pcm))
        if "fail" in self.texts[:1]:
            raise RuntimeError("the recognizer failed")
        return self.texts.pop(0) if self.texts else ""


class FakeTts:
    name = "fake-tts"
    sample_rate = 24_000

    def __init__(self, bytes_per_word: int = 480) -> None:
        self.bytes_per_word = bytes_per_word
        self.spoken: list[str] = []

    def synthesize(self, text: str, on_audio: object) -> None:
        assert callable(on_audio)
        if "explode" in text:
            raise RuntimeError("the synthesizer failed")
        self.spoken.append(text)
        for _ in text.split():
            on_audio(b"\x01\x00" * (self.bytes_per_word // 2))
