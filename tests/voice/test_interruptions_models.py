"""Interruptions with real speech: the real worker and models, a synthetic patient (A-43).

The patient is our own text-to-speech in another voice, mixed over the assistant's playback the way
a microphone would pick it up. Manual (`make voice-models-test`): it needs the speech models. It
shows the whole chain works on real audio; it does not show that real callers behave like
synthetic speech, which is cleaner than a human's.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from pathlib import Path

import numpy as np
import pytest

from riverbend.voice import protocol as p
from riverbend.voice.config import default_models_dir
from riverbend.voice.session import CallState, VoiceSession
from riverbend.voice.supervisor import WorkerProcess
from riverbend.voice.worker.engines import ModelPaths, SherpaKokoro
from tests.voice.conftest import FakeBrowser, run
from tests.voice.stubs import StubAgent

pytestmark = pytest.mark.voice_models
REPLY = (
    "I found openings on Monday at one o'clock. Tuesday at two. Wednesday at three. "
    "Which suits you?"
)
FRAME = 512
PATIENT_VOICE = 11  # am_adam: a different speaker from the assistant's


def models_dir() -> Path:
    configured = os.environ.get("RIVERBEND_VOICE_MODELS", "").strip()
    return Path(configured) if configured else default_models_dir()


def to_16k(pcm_24k: bytes) -> np.ndarray:
    samples = np.frombuffer(pcm_24k, dtype="<i2").astype(np.float32)
    positions = np.linspace(0, len(samples) - 1, len(samples) * 2 // 3)
    return np.interp(positions, np.arange(len(samples)), samples)


def patient_says(text: str, *, speed: float = 1.0) -> np.ndarray:
    """What the patient says, 16 kHz, from our own synthesizer in a different voice."""
    import sherpa_onnx

    tts = SherpaKokoro(ModelPaths(models_dir()))
    config = sherpa_onnx.GenerationConfig()
    config.sid, config.speed = PATIENT_VOICE, speed
    config.phoneme_codepoints = [[ord(c) for c in chunk] for chunk in tts.phonemizer.chunks(text)]
    audio = tts._tts.generate("", config)
    pcm = (np.asarray(audio.samples) * 32767).astype("<i2").tobytes()
    return to_16k(pcm)


def mic(patient: np.ndarray, agent_audio: np.ndarray, agent_gain: float) -> list[bytes]:
    """What the microphone hears: the patient over the assistant's own voice, then silence."""
    length = max(len(patient), len(agent_audio)) + FRAME * 30  # silence to end the turn
    mixed = np.zeros(length, dtype=np.float32)
    mixed[: len(patient)] += patient
    mixed[: len(agent_audio)] += agent_audio * agent_gain
    mixed = np.clip(mixed, -32768, 32767).astype("<i2")
    usable = len(mixed) - len(mixed) % FRAME
    return [mixed[i : i + FRAME].tobytes() for i in range(0, usable, FRAME)]


class RealCall:
    def __init__(self, agent: StubAgent) -> None:
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": os.environ.get("HOME", ""),
            "RIVERBEND_VOICE_MODELS": str(models_dir()),
            "VOICE_SILENCE_MS": "500",
        }
        self.worker = WorkerProcess([sys.executable, "-m", "riverbend.voice.worker"], env)
        self.browser = FakeBrowser()
        self.agent = agent
        self.session = VoiceSession(
            self.worker,
            self.browser,
            agent,
            "Hello there.",
            silence_ms=500,
            clock=time.perf_counter,
        )

    async def open(self) -> None:
        await self.worker.start()
        self._pump = asyncio.create_task(self.session.pump())
        await self.session.start()
        await self.browser.wait_for("reply_done", timeout=60)
        await self.session.on_control({"type": "playback_done"})

    async def reply_is_playing(self) -> np.ndarray:
        """Have the agent answer, wait until it has been synthesized, and return its audio."""
        before = len(self.browser.audio)
        await self.session.on_microphone(bytes(FRAME * 2))
        self.session.state = CallState.LISTENING
        await self.session._start_turn("tell me the openings")
        await self.browser.wait_for("reply_done", count=2, timeout=60)
        return to_16k(b"".join(self.browser.audio[before:]))

    async def feed(self, frames: list[bytes]) -> None:
        for frame in frames:
            await self.session.on_microphone(frame)
            await asyncio.sleep(0)  # let the reader run, as real-time audio would

    async def close(self) -> None:
        await self.session.end()
        self._pump.cancel()
        await asyncio.gather(self._pump, return_exceptions=True)
        await self.worker.stop()


def scenario(agent: StubAgent, steps: object) -> RealCall:
    holder: dict[str, RealCall] = {}

    async def go() -> None:
        call = RealCall(agent)
        holder["call"] = call
        try:
            await call.open()
            await steps(call)  # type: ignore[operator]
        finally:
            await call.close()

    run(go)
    return holder["call"]


def test_a_synthetic_patient_talking_over_the_assistant_stops_it_and_is_heard() -> None:
    patient = patient_says("Wait, I need a different day please.")
    agent = StubAgent(REPLY)

    async def steps(call: RealCall) -> None:
        playing = await call.reply_is_playing()
        await call.feed(mic(patient, playing, agent_gain=0.2))
        await call.browser.wait_for("duck", timeout=60)
        await call.browser.wait_for("stop", timeout=60)
        await call.browser.wait_for("reply", count=2, timeout=60)

    call = scenario(agent, steps)
    heard = call.agent.heard[-1].casefold()
    assert "different day" in heard or "different" in heard
    assert call.agent.trimmed  # the history was cut to what had been heard


def test_a_synthetic_okay_over_the_assistant_dips_the_volume_and_the_reply_goes_on() -> None:
    patient = patient_says("Yeah, okay.")  # long enough to count as speech
    agent = StubAgent(REPLY)

    async def steps(call: RealCall) -> None:
        playing = await call.reply_is_playing()
        # What is left of the assistant's voice after the browser's echo cancellation: faint.
        await call.feed(mic(patient, playing, agent_gain=0.03))
        await call.browser.wait_for("duck", timeout=60)
        await call.browser.wait_for("unduck", timeout=60)
        assert not call.browser.of_type("stop")

    call = scenario(agent, steps)
    assert call.agent.heard == ["tell me the openings"]


def test_the_assistants_own_voice_fed_back_is_an_echo_and_the_reply_goes_on() -> None:
    agent = StubAgent(REPLY)

    async def steps(call: RealCall) -> None:
        playing = await call.reply_is_playing()
        silent_patient = np.zeros(0, dtype=np.float32)
        await call.feed(mic(silent_patient, playing, agent_gain=0.6))  # only its own voice
        await call.browser.wait_for("duck", timeout=60)
        await call.browser.wait_for("unduck", timeout=60)
        assert [m["reason"] for m in call.browser.of_type("ignored")][-1] in ("echo", "backchannel")
        assert not call.browser.of_type("stop")

    call = scenario(agent, steps)
    assert call.agent.heard == ["tell me the openings"]


def test_steady_noise_over_the_assistant_is_not_speech_and_never_ducks() -> None:
    rng = np.random.default_rng(7)
    noise = (rng.standard_normal(16_000 * 2) * 1500).astype(np.float32)
    agent = StubAgent(REPLY)

    async def steps(call: RealCall) -> None:
        playing = await call.reply_is_playing()
        await call.feed(mic(noise, playing, agent_gain=0.0))
        assert not call.browser.of_type("duck")
        assert not call.browser.of_type("stop")

    call = scenario(agent, steps)
    assert call.agent.heard == ["tell me the openings"]


def test_a_cancel_reaches_the_real_engine_and_stops_the_synthesis_early() -> None:
    agent = StubAgent("One two three four five six seven eight nine ten. " * 6)

    async def steps(call: RealCall) -> None:
        before = len(call.browser.audio)
        await call.session._start_turn("go")
        await call.browser.wait_for("reply", count=1, timeout=60)
        await call.browser.wait_for("segment", timeout=60)
        await call.worker.send(p.Cancel())
        call.session._pending.clear()
        await asyncio.sleep(1.0)
        full = 6 * 2.5 * 24_000 * 2  # six sentences, about two and a half seconds each
        assert sum(len(a) for a in call.browser.audio[before:]) < full * 0.7

    scenario(agent, steps)
