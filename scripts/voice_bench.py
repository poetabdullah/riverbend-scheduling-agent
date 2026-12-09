"""Time the speech engines on this machine so the latency numbers in docs/VOICE.md are repeatable.

`make voice-bench` times the recognizer on a 5 s clip and the synthesizer on a short and a long
sentence, over several runs, and prints a table. The clip is made by the synthesizer itself (no
recorded human voice is kept in the repo), so recognition time is an indication, not a benchmark
of accuracy. Nothing here calls a hosted model.
"""

from __future__ import annotations

import argparse
import os
import resource
import statistics
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np

from riverbend.voice.config import default_models_dir
from riverbend.voice.turns import SAMPLE_RATE
from riverbend.voice.worker.engines import Stt, Tts

SHORT = "Your appointment is booked."
LONG = (
    "Your appointment is booked for Monday fourteen December at twelve noon. "
    "Your confirmation code is S, G, P, M, H, B, one, zero."
)
CLIP_SECONDS = 5


def to_16k(pcm: bytes, source_rate: int) -> bytes:
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    count = len(samples) * SAMPLE_RATE // source_rate
    positions = np.linspace(0, len(samples) - 1, count)
    return np.interp(positions, np.arange(len(samples)), samples).astype("<i2").tobytes()


def speak(tts: Tts, text: str, clock: Callable[[], float]) -> tuple[float, float, bytes]:
    """(seconds to the first audio, seconds in all, the audio) for one synthesis."""
    started = clock()
    first: list[float] = []
    pieces: list[bytes] = []

    def piece(pcm: bytes) -> bool:
        if not first:
            first.append(clock() - started)
        pieces.append(pcm)
        return True

    tts.synthesize(text, piece)
    return (first[0] if first else 0.0, clock() - started, b"".join(pieces))


def bench(stt: Stt, tts: Tts, runs: int, clock: Callable[[], float]) -> list[str]:
    rows = ["| step | median | worst | note |", "|---|---|---|---|"]
    for label, text in (("TTS short sentence", SHORT), ("TTS two sentences", LONG)):
        firsts, totals, audio = [], [], b""
        for _ in range(runs):
            first, total, audio = speak(tts, text, clock)
            firsts.append(first)
            totals.append(total)
        seconds = len(audio) / 2 / tts.sample_rate
        rows.append(
            f"| {label}, first audio | {statistics.median(firsts):.2f} s | {max(firsts):.2f} s "
            f"| {seconds:.1f} s of speech, {statistics.median(totals) / seconds:.2f}x real time |"
        )
    clip = to_16k(speak(tts, LONG, clock)[2], tts.sample_rate)[: CLIP_SECONDS * SAMPLE_RATE * 2]
    times = []
    for _ in range(runs):
        started = clock()
        stt.transcribe(clip)
        times.append(clock() - started)
    rows.append(
        f"| STT, {len(clip) / 2 / SAMPLE_RATE:.0f} s clip | {statistics.median(times):.2f} s "
        f"| {max(times):.2f} s | clip is synthetic speech |"
    )
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    rows.append(f"| peak memory (this process) | {peak / 1e9:.2f} GB | | macOS reports bytes |")
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Time the local speech engines.")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--models", type=Path)
    args = parser.parse_args(argv)
    from riverbend.voice.worker.engines import (
        ModelPaths,
        ModelsMissing,
        SherpaKokoro,
        SherpaParakeet,
    )

    configured = os.environ.get("RIVERBEND_VOICE_MODELS", "").strip()
    paths = ModelPaths(args.models or (Path(configured) if configured else default_models_dir()))
    try:
        paths.require()
    except ModelsMissing as problem:
        print(problem)
        return 1
    rows = bench(SherpaParakeet(paths), SherpaKokoro(paths), args.runs, time.perf_counter)
    print("\n".join(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
