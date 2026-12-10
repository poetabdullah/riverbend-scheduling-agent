"""`python -m riverbend.voice.worker`: speak the worker protocol on stdin and stdout (A-33)."""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable, Mapping
from typing import IO

from riverbend.voice.config import VoiceSettings
from riverbend.voice.errors import EXIT_ESPEAK_UNAVAILABLE, EXIT_MODELS_MISSING
from riverbend.voice.worker.engines import (
    ModelPaths,
    ModelsMissing,
    SherpaKokoro,
    SherpaParakeet,
    SherpaVad,
    Stt,
    Tts,
    Vad,
)
from riverbend.voice.worker.espeak import EspeakUnavailable
from riverbend.voice.worker.loop import WorkerLoop

Engines = Callable[[ModelPaths], tuple[Vad, Stt, Tts]]


def sherpa_engines(paths: ModelPaths) -> tuple[Vad, Stt, Tts]:
    threshold = VoiceSettings.from_env(os.environ).vad_threshold  # VOICE_* reach the worker
    return SherpaVad(paths, threshold), SherpaParakeet(paths), SherpaKokoro(paths)


def serve(
    environ: Mapping[str, str],
    source: IO[bytes],
    sink: IO[bytes],
    engines: Engines = sherpa_engines,
) -> int:
    """Load the models and run the loop; returns the process exit code."""
    settings = VoiceSettings.from_env(environ)
    paths = ModelPaths(settings.models_dir)
    try:
        paths.require()
    except ModelsMissing as problem:
        print(str(problem), file=sys.stderr)
        return EXIT_MODELS_MISSING
    try:
        vad, stt, tts = engines(paths)
    except EspeakUnavailable as problem:
        print(f"The pronunciation library could not be loaded: {problem}", file=sys.stderr)
        return EXIT_ESPEAK_UNAVAILABLE
    loop = WorkerLoop(
        source, sink, vad=vad, stt=stt, tts=tts, turns=settings.turns, clock=time.perf_counter
    )
    return loop.run()


def main() -> int:
    # Keep the protocol stream private: whatever a library prints goes to stderr instead.
    protocol_out = os.fdopen(os.dup(1), "wb", buffering=0)
    os.dup2(2, 1)
    return serve(os.environ, sys.stdin.buffer, protocol_out)


if __name__ == "__main__":
    sys.exit(main())
