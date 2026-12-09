"""`python -m riverbend.voice.worker`: speak the worker protocol on stdin and stdout (A-33)."""

from __future__ import annotations

import os
import sys
import time

from riverbend.voice.config import VoiceSettings
from riverbend.voice.worker.engines import (
    ModelPaths,
    ModelsMissing,
    SherpaKokoro,
    SherpaParakeet,
    SherpaVad,
)
from riverbend.voice.worker.loop import WorkerLoop


def main() -> int:
    # Keep the protocol stream private: whatever a library prints goes to stderr instead.
    protocol_out = os.fdopen(os.dup(1), "wb", buffering=0)
    os.dup2(2, 1)
    settings = VoiceSettings.from_env(os.environ)
    paths = ModelPaths(settings.models_dir)
    try:
        paths.require()
    except ModelsMissing as problem:
        print(str(problem), file=sys.stderr)
        return 3
    loop = WorkerLoop(
        sys.stdin.buffer,
        protocol_out,
        vad=SherpaVad(paths),
        stt=SherpaParakeet(paths),
        tts=SherpaKokoro(paths),
        turns=settings.turns,
        clock=time.perf_counter,
    )
    return loop.run()


if __name__ == "__main__":
    sys.exit(main())
