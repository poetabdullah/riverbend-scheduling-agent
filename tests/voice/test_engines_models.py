"""The real speech engines and the real worker process, on the downloaded models (R-168).

Manual: `make voice-models-test` (needs `make voice-models` first). These prove the integration on
the maintainer's machine; CI runs the same protocol against the fake worker instead.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

import numpy as np
import pytest

from riverbend.voice import protocol as p
from riverbend.voice.config import default_models_dir
from riverbend.voice.supervisor import WorkerProcess
from riverbend.voice.turns import FRAME_SAMPLES
from riverbend.voice.worker.engines import (
    ModelPaths,
    SherpaKokoro,
    SherpaParakeet,
    SherpaVad,
)
from tests.voice.conftest import run
from tests.voice.fakes import silence_frame

pytestmark = pytest.mark.voice_models
SENTENCE = "Your appointment is booked for Monday at noon."


def models_dir() -> Path:
    configured = os.environ.get("RIVERBEND_VOICE_MODELS", "").strip()
    return Path(configured) if configured else default_models_dir()


def to_16k(pcm_24k: bytes) -> bytes:
    samples = np.frombuffer(pcm_24k, dtype="<i2").astype(np.float32)
    positions = np.linspace(0, len(samples) - 1, len(samples) * 2 // 3)
    return np.interp(positions, np.arange(len(samples)), samples).astype("<i2").tobytes()


def speak(tts: SherpaKokoro, text: str) -> bytes:
    pieces: list[bytes] = []
    tts.synthesize(text, pieces.append)
    return to_16k(b"".join(pieces))


def test_synthesized_speech_is_recognized_and_seen_as_speech_by_the_vad() -> None:
    paths = ModelPaths(models_dir())
    paths.require()
    audio = speak(SherpaKokoro(paths), SENTENCE)
    assert len(audio) > 16_000  # more than half a second of 16 kHz audio
    assert "appointment" in SherpaParakeet(paths).transcribe(audio).lower()
    vad = SherpaVad(paths)
    frames = [
        audio[i : i + FRAME_SAMPLES * 2] for i in range(0, len(audio) - 1023, FRAME_SAMPLES * 2)
    ]
    flags = [vad.is_speech(frame) for frame in frames]
    assert sum(flags) > len(flags) // 2
    vad.reset()
    assert not any(vad.is_speech(silence_frame()) for _ in range(20))


def test_the_real_worker_speaks_then_hears_its_own_speech_and_transcribes_it() -> None:
    async def scenario() -> tuple[int, str]:
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": os.environ.get("HOME", ""),
            "RIVERBEND_VOICE_MODELS": str(models_dir()),
            "VOICE_SILENCE_MS": "500",
        }
        worker = WorkerProcess([sys.executable, "-m", "riverbend.voice.worker"], env)
        try:
            ready = await worker.start()
            assert ready.tts_sample_rate == 24_000
            await worker.send(p.Synthesize(id=1, text=SENTENCE))
            pieces: list[bytes] = []
            while True:
                message, payload = await worker.receive()
                if isinstance(message, p.AudioOut):
                    pieces.append(payload)
                if isinstance(message, p.SynthDone):
                    first_ms = message.first_audio_ms
                    break
            heard = to_16k(b"".join(pieces)) + silence_frame() * 24
            for start in range(0, len(heard), 3200):
                await worker.send(p.Audio(), heard[start : start + 3200])
            while True:
                message, _ = await asyncio.wait_for(worker.receive(), 30)
                if isinstance(message, p.Transcript):
                    return first_ms, message.text
        finally:
            await worker.stop()

    first_ms, text = run(scenario)
    assert first_ms > 0
    assert "appointment" in text.lower()


def test_a_whole_call_over_the_websocket_with_the_real_worker_and_a_stub_agent() -> None:
    """Browser stand-in -> server -> real worker -> agent -> real worker -> browser stand-in."""
    import json

    from fastapi.testclient import TestClient

    from riverbend.voice.server import create_voice_app
    from riverbend.voice.session import CallAgent
    from tests.voice.test_session import StubAgent

    paths = ModelPaths(models_dir())
    paths.require()
    question = speak(SherpaKokoro(paths), "I would like to book a follow up visit.")
    agent = StubAgent("Sure. What day works for you?")
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", ""),
        "RIVERBEND_VOICE_MODELS": str(paths.root),
        "VOICE_SILENCE_MS": "500",
    }
    worker = WorkerProcess([sys.executable, "-m", "riverbend.voice.worker"], env)

    def build() -> tuple[CallAgent, str]:
        return agent, "Hello, this is the scheduling assistant."

    app = create_voice_app(worker, build, silence_ms=500)
    headers = {"origin": "http://localhost:8765", "host": "localhost:8765"}
    with (
        TestClient(app, base_url="http://localhost:8765") as client,
        client.websocket_connect("/ws", headers=headers) as socket,
    ):
        spoken = 0
        seen: dict[str, dict[str, object]] = {}
        sent = False
        while "metrics" not in seen:
            frame = socket.receive()
            if frame.get("bytes") is not None:
                spoken += len(frame["bytes"])
                continue
            message = json.loads(frame["text"])
            seen[message["type"]] = message
            if message["type"] == "reply_done" and not sent:
                socket.send_text(json.dumps({"type": "playback_done"}))
                heard = question + silence_frame() * 30
                for start in range(0, len(heard), 1024):
                    socket.send_bytes(heard[start : start + 1024])
                sent = True
        socket.send_text(json.dumps({"type": "hangup"}))
    assert "follow" in str(seen["transcript"]["text"]).lower()
    assert agent.heard
    assert spoken > 24_000 * 2  # more than a second of 24 kHz speech came back
    assert int(str(seen["metrics"]["first_answer_audio_ms"])) > 0
