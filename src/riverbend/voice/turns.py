"""When does a spoken turn start and end? A small state machine over voice-activity flags.

Automatic mode (A-35, R-165): a turn starts at the first speech frame (a short pre-roll is kept so
the first syllable is not clipped) and ends after `silence_ms` without speech. Speech with less
than `min_utterance_ms` of voiced audio is discarded as a cough or click. Push-to-talk mode: the
turn is the audio between `press` and `release`, and the voice-activity flags are ignored.
Pure logic over PCM frames: no models, no clock, no I/O.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Final, Literal

SAMPLE_RATE: Final = 16_000
FRAME_SAMPLES: Final = 512  # the window Silero VAD scores; 32 ms at 16 kHz
BYTES_PER_SAMPLE: Final = 2
_TRAILING_SILENCE_KEPT_MS: Final = 200


# How sure Silero must be that a frame is speech. Stricter than its 0.5 so that room noise and the
# assistant's own voice, quieter than the patient's, are less often taken for a turn.
DEFAULT_VAD_THRESHOLD = 0.65


@dataclass(frozen=True)
class TurnConfig:
    silence_ms: int = 700
    min_utterance_ms: int = 500
    max_utterance_ms: int = 30_000
    barge_in_ms: int = 700  # speech this long counts as speech, not a cough or a click (A-43)
    pre_roll_ms: int = 320

    def __post_init__(self) -> None:
        if min(self.silence_ms, self.min_utterance_ms, self.max_utterance_ms, self.barge_in_ms) < 1:
            raise ValueError("turn thresholds must be positive")
        if self.pre_roll_ms < 0:
            raise ValueError("the pre-roll cannot be negative")


@dataclass(frozen=True)
class SpeechStarted:
    pass


@dataclass(frozen=True)
class SpeechConfirmed:
    voiced_ms: int


@dataclass(frozen=True)
class TurnEnded:
    audio: bytes  # 16 kHz mono 16-bit PCM
    audio_ms: int


@dataclass(frozen=True)
class TurnDropped:
    reason: Literal["too_short"]


TurnEvent = SpeechStarted | SpeechConfirmed | TurnEnded | TurnDropped
FRAME_MS: Final = FRAME_SAMPLES * 1000 // SAMPLE_RATE


class TurnDetector:
    def __init__(self, config: TurnConfig | None = None) -> None:
        self.config = config or TurnConfig()
        self.mode: Literal["auto", "ptt"] = "auto"
        # The first speech frame is appended too, so the buffer holds one more than the pre-roll.
        self._pre_roll: deque[bytes] = deque(maxlen=self.config.pre_roll_ms // FRAME_MS + 1)
        self._frames: list[bytes] = []
        self._active = False
        self._voiced = 0
        self._silent = 0
        self._confirmed = False

    def set_mode(self, mode: Literal["auto", "ptt"]) -> None:
        self.reset()
        self.mode = mode

    def reset(self) -> None:
        self._pre_roll.clear()
        self._frames = []
        self._active = False
        self._voiced = 0
        self._silent = 0
        self._confirmed = False

    def feed(self, frame: bytes, speech: bool) -> list[TurnEvent]:
        """One 32 ms frame and the voice-activity flag for it."""
        if self.mode == "ptt":
            if not self._active:
                return []
            self._frames.append(frame)
            if len(self._frames) * FRAME_MS >= self.config.max_utterance_ms:
                self._voiced = len(self._frames)  # a lost key-up must not buffer without end
                return [self._finish()]
            return []
        if not self._active:
            self._pre_roll.append(frame)
            if not speech:
                return []
            self._frames = list(self._pre_roll)
            self._pre_roll.clear()
            self._active, self._voiced, self._silent = True, 1, 0
            return [SpeechStarted(), *self._confirm()]
        self._frames.append(frame)
        self._voiced, self._silent = (
            (self._voiced + 1, 0) if speech else (self._voiced, self._silent + 1)
        )
        events = self._confirm()
        too_long = len(self._frames) * FRAME_MS >= self.config.max_utterance_ms
        if self._silent * FRAME_MS >= self.config.silence_ms or too_long:
            events.append(self._finish())
        return events

    def _confirm(self) -> list[TurnEvent]:
        """One `SpeechConfirmed` per utterance, once the voiced audio is long enough."""
        if self._confirmed or self._voiced * FRAME_MS < self.config.barge_in_ms:
            return []
        self._confirmed = True
        return [SpeechConfirmed(self._voiced * FRAME_MS)]

    def press(self) -> list[TurnEvent]:
        """Push-to-talk key down. Ignored in automatic mode."""
        if self.mode != "ptt":
            return []
        self._frames, self._active, self._voiced = [], True, 0
        return [SpeechStarted()]

    def release(self) -> list[TurnEvent]:
        """Push-to-talk key up: the turn ends now."""
        if self.mode != "ptt" or not self._active:
            return []
        self._voiced = len(self._frames)  # every held frame counts as voiced
        return [self._finish()]

    def _finish(self) -> TurnEvent:
        frames, voiced = self._frames, self._voiced
        trailing = self._silent if self.mode == "auto" else 0
        extra = max(0, trailing - _TRAILING_SILENCE_KEPT_MS // FRAME_MS)
        if extra:
            frames = frames[:-extra]
        self.reset()
        if voiced * FRAME_MS < self.config.min_utterance_ms:
            return TurnDropped("too_short")
        return TurnEnded(b"".join(frames), len(frames) * FRAME_MS)
