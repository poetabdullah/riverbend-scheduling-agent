"""The worker's entry point and its model folder (R-168, R-161's exit-code contract)."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from riverbend.voice import protocol as p
from riverbend.voice.config import VoiceSettings
from riverbend.voice.errors import EXIT_ESPEAK_UNAVAILABLE, EXIT_MODELS_MISSING
from riverbend.voice.turns import TurnConfig
from riverbend.voice.worker import __main__ as worker_main
from riverbend.voice.worker.engines import (
    KOKORO_DIR,
    PARAKEET_DIR,
    VAD_FILE,
    ModelPaths,
    ModelsMissing,
    Stt,
    Tts,
    Vad,
)
from riverbend.voice.worker.espeak import EspeakUnavailable
from tests.voice.fakes import FakeStt, FakeTts, FakeVad

PINS = Path(__file__).resolve().parents[2] / "scripts" / "voice_models.json"


def lay_out_models(root: Path) -> None:
    for relative in (VAD_FILE, f"{PARAKEET_DIR}/encoder.int8.onnx", f"{KOKORO_DIR}/model.onnx"):
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"")


def fake_engines(_paths: ModelPaths) -> tuple[Vad, Stt, Tts]:
    return FakeVad(), FakeStt(), FakeTts()


def test_missing_models_exit_with_the_code_the_server_reads_and_name_the_fix(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = worker_main.serve(
        {"RIVERBEND_VOICE_MODELS": str(tmp_path)}, io.BytesIO(), io.BytesIO(), fake_engines
    )
    assert code == EXIT_MODELS_MISSING
    assert EXIT_MODELS_MISSING == 3  # the fake worker and the docs rely on the number
    assert "make voice-models" in capsys.readouterr().err


def test_with_the_models_in_place_the_worker_loop_runs_with_the_configured_thresholds(
    tmp_path: Path,
) -> None:
    lay_out_models(tmp_path)
    sink = io.BytesIO()
    source = io.BytesIO(p.encode(p.Hello(version=p.PROTOCOL_VERSION)))
    code = worker_main.serve(
        {"RIVERBEND_VOICE_MODELS": str(tmp_path), "VOICE_SILENCE_MS": "900"},
        source,
        sink,
        fake_engines,
    )
    assert code == 0
    ready, _ = p.decode_from_worker(sink.getvalue()[4:])
    assert isinstance(ready, p.Ready)
    assert ready.stt == "fake-stt"


def test_the_model_folder_check_names_every_missing_file(tmp_path: Path) -> None:
    paths = ModelPaths(tmp_path)
    with pytest.raises(ModelsMissing) as problem:
        paths.require()
    for name in (VAD_FILE, "encoder.int8.onnx", "model.onnx"):
        assert name in str(problem.value)
    lay_out_models(tmp_path)
    paths.require()


def test_what_the_worker_looks_for_is_what_the_download_script_installs() -> None:
    pinned = {entry["name"] for entry in json.loads(PINS.read_text(encoding="utf-8"))}
    assert pinned == {VAD_FILE, PARAKEET_DIR, KOKORO_DIR}


def test_the_turn_defaults_are_the_documented_ones() -> None:
    defaults = TurnConfig()
    assert (defaults.silence_ms, defaults.min_utterance_ms, defaults.barge_in_ms) == (700, 500, 700)
    assert VoiceSettings.from_env({}).vad_threshold == 0.65  # stricter than Silero's own 0.5


def test_an_unloadable_pronunciation_library_exits_with_its_own_code_and_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lay_out_models(tmp_path)

    def no_library(_paths: ModelPaths) -> tuple[Vad, Stt, Tts]:
        raise EspeakUnavailable("cannot load espeak-ng from /nowhere")

    code = worker_main.serve(
        {"RIVERBEND_VOICE_MODELS": str(tmp_path)}, io.BytesIO(), io.BytesIO(), no_library
    )
    assert code == EXIT_ESPEAK_UNAVAILABLE == 4
    assert "pronunciation library could not be loaded" in capsys.readouterr().err
