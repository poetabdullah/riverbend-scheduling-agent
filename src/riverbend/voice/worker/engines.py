"""The three speech engines behind small interfaces, and their sherpa-onnx implementations.

sherpa-onnx bundles its own runtime, so it installs on an Intel Mac where `onnxruntime` and
`torch` do not (A-32). The loop and the tests use the interfaces; only this file imports the
library. The classes here need the downloaded models, so `tests/voice/test_engines_models.py`
exercises them and is skipped when the models are absent (`make voice-models-test`).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol

import numpy as np

from riverbend.voice.turns import DEFAULT_VAD_THRESHOLD, FRAME_SAMPLES, SAMPLE_RATE
from riverbend.voice.worker.espeak import Espeak, EspeakUnavailable
from riverbend.voice.worker.phonemes import Phonemizer, load_lexicon, load_tokens

# Speaker 3 is `af_heart`, read from the model's own speaker table (metadata `id2speaker`).
KOKORO_SPEAKER_ID: Final = 3
TTS_SAMPLE_RATE: Final = 24_000
_THREADS: Final = 4

PARAKEET_DIR: Final = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"
KOKORO_DIR: Final = "kokoro-multi-lang-v1_0"
VAD_FILE: Final = "silero_vad.onnx"


class Vad(Protocol):
    def is_speech(self, frame: bytes) -> bool: ...
    def reset(self) -> None: ...


class Stt(Protocol):
    name: str
    confidence: float  # of the last transcription: its least certain word piece, 0 to 1

    def transcribe(self, pcm: bytes) -> str: ...


class Tts(Protocol):
    name: str
    sample_rate: int

    def synthesize(self, text: str, on_audio: Callable[[bytes], bool]) -> None:
        """Speak `text`, calling `on_audio` with 16-bit PCM as each piece is ready; when it
        returns False the request was cancelled and synthesis stops."""
        ...


class ModelsMissing(FileNotFoundError):
    pass


@dataclass(frozen=True)
class ModelPaths:
    root: Path

    @property
    def vad(self) -> Path:
        return self.root / VAD_FILE

    @property
    def parakeet(self) -> Path:
        return self.root / PARAKEET_DIR

    @property
    def kokoro(self) -> Path:
        return self.root / KOKORO_DIR

    def require(self) -> None:
        wanted = [self.vad, self.parakeet / "encoder.int8.onnx", self.kokoro / "model.onnx"]
        missing = [str(path) for path in wanted if not path.exists()]
        if missing:
            raise ModelsMissing(
                f"speech models not found ({', '.join(missing)}); run `make voice-models`"
            )


def _floats(pcm: bytes) -> np.ndarray:
    return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0


class SherpaVad:
    """Silero voice activity detection, one 32 ms frame at a time."""

    def __init__(self, paths: ModelPaths, threshold: float = DEFAULT_VAD_THRESHOLD) -> None:
        import sherpa_onnx

        silero = sherpa_onnx.SileroVadModelConfig(
            model=str(paths.vad),
            threshold=threshold,
            min_silence_duration=0.1,
            min_speech_duration=0.05,
            window_size=FRAME_SAMPLES,
        )
        config = sherpa_onnx.VadModelConfig(silero_vad=silero, sample_rate=SAMPLE_RATE)
        self._detector = sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=30)

    def is_speech(self, frame: bytes) -> bool:
        self._detector.accept_waveform(_floats(frame))
        while not self._detector.empty():  # finished segments are not needed, only the flag
            self._detector.pop()
        return bool(self._detector.is_speech_detected())

    def reset(self) -> None:
        self._detector.reset()


class SherpaParakeet:
    name = "parakeet-tdt-0.6b-v2-int8"

    def __init__(self, paths: ModelPaths) -> None:
        import sherpa_onnx

        folder = paths.parakeet
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(folder / "encoder.int8.onnx"),
            decoder=str(folder / "decoder.int8.onnx"),
            joiner=str(folder / "joiner.int8.onnx"),
            tokens=str(folder / "tokens.txt"),
            model_type="nemo_transducer",
            num_threads=_THREADS,
        )
        self.confidence = 1.0

    def transcribe(self, pcm: bytes) -> str:
        stream = self._recognizer.create_stream()
        stream.accept_waveform(SAMPLE_RATE, _floats(pcm))
        self._recognizer.decode_stream(stream)
        result = stream.result
        # The least certain word piece decides: right transcripts never fell below 0.69, wrong
        # ones always did below 0.42 (a synthetic set, docs/VOICE.md).
        log_probs = list(result.ys_log_probs)
        self.confidence = math.exp(min(log_probs)) if log_probs else 1.0
        return str(result.text).strip()


class SherpaKokoro:
    name = "kokoro-multi-lang-v1.0-fp32"
    sample_rate = TTS_SAMPLE_RATE

    def __init__(self, paths: ModelPaths) -> None:
        import sherpa_onnx

        folder = paths.kokoro
        kokoro = sherpa_onnx.OfflineTtsKokoroModelConfig(
            model=str(folder / "model.onnx"),
            voices=str(folder / "voices.bin"),
            tokens=str(folder / "tokens.txt"),
            data_dir=str(folder / "espeak-ng-data"),
            dict_dir=str(folder / "dict"),
            lexicon=str(folder / "lexicon-us-en.txt"),
        )
        model = sherpa_onnx.OfflineTtsModelConfig(kokoro=kokoro, num_threads=_THREADS)
        self._tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=model))
        self.phonemizer = Phonemizer(
            load_lexicon(folder / "lexicon-us-en.txt"),
            load_tokens(folder / "tokens.txt"),
            load_espeak().phonemes,
        )

    def synthesize(self, text: str, on_audio: Callable[[bytes], bool]) -> None:
        chunks = self.phonemizer.chunks(text)
        if not chunks:
            return
        delivered = False

        def piece(samples: np.ndarray, _progress: float) -> int:
            nonlocal delivered
            delivered = True
            return 1 if on_audio(_pcm16(samples)) else 0  # 0 stops the engine

        import sherpa_onnx

        config = sherpa_onnx.GenerationConfig()
        config.sid = KOKORO_SPEAKER_ID
        config.speed = 1.0
        config.phoneme_codepoints = [[ord(char) for char in chunk] for chunk in chunks]
        audio = self._tts.generate("", config, callback=piece)
        if not delivered:  # a build that returns the audio whole instead of in pieces
            deliver_whole(np.asarray(audio.samples, dtype=np.float32), on_audio)


def deliver_whole(samples: np.ndarray, on_audio: Callable[[bytes], bool]) -> None:
    """Hand over audio the engine returned in one piece; none at all for a reply is an error."""
    if samples.size == 0:
        raise RuntimeError("the speech engine returned no audio for a non-empty reply")
    on_audio(_pcm16(samples))


def load_espeak() -> Espeak:
    """The pronunciation library, or `EspeakUnavailable` saying why not (R-193)."""
    try:
        import espeakng_loader
    except ImportError as problem:
        raise EspeakUnavailable(f"espeakng-loader is not installed: {problem}") from problem
    return Espeak(espeakng_loader.get_library_path(), espeakng_loader.get_data_path())


def _pcm16(samples: np.ndarray) -> bytes:
    clipped = np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0)
    return bytes((clipped * 32767.0).astype("<i2").tobytes())


def time_ms(start: float, end: float) -> int:
    return round((end - start) * 1000)
