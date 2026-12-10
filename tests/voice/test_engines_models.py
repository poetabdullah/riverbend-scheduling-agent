"""The real speech engines and the real worker process, on the downloaded models (R-168).

Manual: `make voice-models-test` (needs `make voice-models` first). These prove the integration on
the maintainer's machine; CI runs the same protocol against the fake worker instead.
"""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import Sized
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
from tests.voice import corpus
from tests.voice.conftest import run
from tests.voice.fakes import silence_frame

pytestmark = pytest.mark.voice_models


def _keep(_pcm: bytes) -> bool:
    return True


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

    def collect(pcm: bytes) -> bool:
        pieces.append(pcm)
        return True

    tts.synthesize(text, collect)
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
    from tests.voice.stubs import StubAgent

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

    app = create_voice_app(worker, build, silence_ms=500, max_utterance_ms=30_000)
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


# --- pronunciation: phonemes for every word, judged by the engine and the recogniser (A-42) ------
SKIPPED = "OOV word skipped"


def hear(models: ModelPaths, written: str) -> str:
    """Render, speak and recognise `written`: what a patient hears, as the recogniser writes it."""
    from riverbend.voice.rendering import render_for_speech

    return SherpaParakeet(models).transcribe(
        speak(SherpaKokoro(models), render_for_speech(written))
    )


def test_the_engine_does_skip_unknown_words_given_as_text_so_the_checks_below_mean_something(
    capfd: pytest.CaptureFixture[str],
) -> None:
    tts = SherpaKokoro(ModelPaths(models_dir()))
    tts._tts.generate("Your visit is at 12:00 PM MST for Siobhan.", sid=3, speed=1.0)
    err = capfd.readouterr().err
    assert f"{SKIPPED}: '12'" in err
    assert f"{SKIPPED}: 'Siobhan'" in err


def test_the_seed_the_recorded_replies_and_made_up_sentences_are_spoken_in_full(
    capfd: pytest.CaptureFixture[str],
) -> None:
    """Every word gets phonemes, none is a symbol the engine lacks, and the engine skips nothing."""
    from riverbend.voice.rendering import render_for_speech

    tts = SherpaKokoro(ModelPaths(models_dir()))
    texts = corpus.everything()
    assert len(texts) > 100
    for text in texts:
        rendered = render_for_speech(text)
        assert all(phonemes for _, phonemes in tts.phonemizer.words(rendered)), text
        tts.synthesize(rendered, _keep)
    assert dict(tts.phonemizer.dropped) == {}  # espeak-ng wrote no symbol the engine has not got
    err = capfd.readouterr().err
    assert sorted(line for line in err.splitlines() if SKIPPED in line) == []


def test_a_sentence_of_known_words_sounds_the_same_by_phonemes_as_by_text() -> None:
    paths = ModelPaths(models_dir())
    sentence = "Hello, this is the clinic. How can I help you today?"
    tts = SherpaKokoro(paths)
    by_text: list[int] = []

    def keep(samples: Sized, _progress: float) -> int:
        by_text.append(len(samples))
        return 1

    tts._tts.generate(sentence, sid=3, speed=1.0, callback=keep)
    by_phonemes: list[int] = []

    def keep_pcm(pcm: bytes) -> bool:
        by_phonemes.append(len(pcm) // 2)
        return True

    tts.synthesize(sentence, keep_pcm)
    assert abs(sum(by_text) - sum(by_phonemes)) < 0.05 * sum(
        by_text
    )  # the same speech to within 5%
    assert hear(paths, sentence).lower().startswith("hello")


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("Siobhan Nguyen is booked.", ("siobhan", "nguyen|nuyen|nuyan|nwin", "booked")),
        ("Jose Garcia is booked.", ("jose", "garcia")),
        ("Mohammed Al-Rashid is booked.", ("mohammed", "rashid")),
        ("Zoe O'Neil is booked.", ("zoe", "neil")),
        ("Xiomara Quigley is booked.", ("mara", "quigley")),
        ("Fitzgerald and Przybylski are booked.", ("fitzgerald",)),
        ("I have openings and details for your visits.", ("openings", "details", "visits")),
        ("Your appointments were verified.", ("appointments", "verified")),
        ("That's right, what's next?", ("that", "right", "what")),
        ("Aetna and Cigna are accepted.", ("etna", "cigna")),
    ],
)
def test_names_and_plurals_are_said_naturally_so_the_recogniser_hears_them(
    written: str, expected: tuple[str, ...]
) -> None:
    heard = hear(ModelPaths(models_dir()), written)
    # "a|b" accepts either spelling: the recogniser writes one sound more than one way ("Nguyen").
    missing = [word for word in expected if not any(o in heard.lower() for o in word.split("|"))]
    assert missing == [], f"{written!r} was heard as {heard!r}"


@pytest.mark.parametrize(
    ("written", "expected"),
    [  # each entry is the ways the recogniser may write one thing it should hear
        ("Your visit is Monday 14 December at 12:00 PM MST.",
         (("14", "fourteenth"), ("noon",), ("mountain",), ("december",))),
        ("I have openings at 8:00 AM and 3:45 PM.",
         (("morning",), ("afternoon",), ("3", "three"), ("45", "forty"))),
        ("Call (303) 555-0142 for help.", (("303",), ("555",), ("0142", "014 2"))),
        ("Your code is SGPMHB10.",
         (("sierra",), ("golf",), ("papa",), ("mike",), ("hotel",), ("bravo",), ("one", "1"),
          ("zero", "0"))),
        ("That's right, I'm Xiomara Nguyen.", (("right",), ("mara", "x-i-o"))),
    ],
)  # fmt: skip
def test_what_the_patient_would_hear_is_what_the_reply_says(
    written: str, expected: tuple[tuple[str, ...], ...]
) -> None:
    """Speak the rendered reply, then recognise it: the numbers and codes are really audible."""
    from riverbend.voice.rendering import render_for_speech

    paths = ModelPaths(models_dir())
    heard = SherpaParakeet(paths).transcribe(speak(SherpaKokoro(paths), render_for_speech(written)))
    lowered = heard.lower()
    missing = [options for options in expected if not any(option in lowered for option in options)]
    assert missing == [], f"{written!r} was heard as {heard!r}"


def test_every_word_the_renderer_can_say_is_in_the_lexicon() -> None:
    from riverbend.voice import rendering
    from riverbend.voice.worker.phonemes import load_lexicon

    lexicon = load_lexicon(ModelPaths(models_dir()).kokoro / "lexicon-us-en.txt")
    said = [rendering.cardinal(n) for n in (*range(1000), 1000, 20_000, 300_000, 999_999)]
    said += [rendering.ordinal(n) for n in range(1, 32)]
    said += [rendering.year_words(y) for y in (1900, 1905, 1985, 2000, 2005, 2010, 2026, 2099)]
    said += list(rendering.NATO.values()) + list(rendering.TIME_ZONES.values())
    said += [rendering.clock(h, m, part) for h in range(1, 13) for m in (0, 5, 30)
             for part in ("AM", "PM", "")]  # fmt: skip
    said += [
        "point percent dollars cents plus minus less than more number degree about at and",
        "then as in of the",
        *rendering._MONTH_NAMES,
    ]
    words = {word for phrase in said for word in phrase.lower().replace(",", " ").split()}
    assert sorted(word for word in words if word not in lexicon) == []
