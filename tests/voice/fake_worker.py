"""A stand-in speech worker that speaks the real protocol with fake engines.

Run as a subprocess by the supervisor, session and server tests. Behaviour by environment:
FAKE_STT (JSON list of transcripts), FAKE_WORD_MS (how long each spoken word lasts),
FAKE_MODE = ok | silent (never answers hello) | refuse
(answers with an error) | ready_old | big_prefix | unknown_type (each answers hello with a
broken reply) | missing (exits 3 like missing models) | crash_on_synth (exits 7).
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from riverbend.voice import protocol as p  # noqa: E402
from riverbend.voice.turns import TurnConfig  # noqa: E402
from riverbend.voice.worker.loop import WorkerLoop  # noqa: E402
from tests.voice.fakes import FakeStt, FakeTts, FakeVad  # noqa: E402


class CrashingTts(FakeTts):
    def synthesize(self, text: str, on_audio: object) -> None:
        os._exit(7)


def main() -> int:
    mode = os.environ.get("FAKE_MODE", "ok")
    out = sys.stdout.buffer
    if mode == "no_espeak":
        print("the pronunciation library could not be loaded", file=sys.stderr)
        return 4
    if mode == "missing":
        print("speech models not found", file=sys.stderr)
        return 3
    if mode == "silent":
        time.sleep(60)
        return 0
    if mode in ("ready_old", "big_prefix", "unknown_type"):
        p.read_body(sys.stdin.buffer)
        if mode == "ready_old":
            out.write(p.encode(p.Ready(version=1, stt="s", tts="t", tts_sample_rate=24000)))
        elif mode == "big_prefix":
            out.write(b"\xff\xff\xff\xff")
        else:
            header = b'{"type":"bogus"}'
            body = len(header).to_bytes(2, "big") + header
            out.write(len(body).to_bytes(4, "big") + body)
        out.flush()
        time.sleep(30)
        return 0
    if mode == "refuse":
        p.read_body(sys.stdin.buffer)
        out.write(p.encode(p.WorkerError(code="version_mismatch", message="no")))
        out.flush()
        return 2
    word_bytes = int(os.environ.get("FAKE_WORD_MS", "10")) * 48  # 24 kHz, 16-bit: 48 bytes per ms
    tts = CrashingTts(word_bytes) if mode == "crash_on_synth" else FakeTts(word_bytes)
    loop = WorkerLoop(
        sys.stdin.buffer,
        out,
        vad=FakeVad(),
        stt=FakeStt(json.loads(os.environ.get("FAKE_STT", "[]"))),
        tts=tts,
        turns=TurnConfig(silence_ms=200, min_utterance_ms=64, pre_roll_ms=0, barge_in_ms=96),
        clock=time.perf_counter,
    )
    code = loop.run()
    if mode == "flood_on_exit":  # still writing output when the call is over
        out.write(bytes(1_000_000))
        out.flush()
    return code


if __name__ == "__main__":
    sys.exit(main())
