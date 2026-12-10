"""`riverbend-voice` wiring: settings, the worker's environment, the shared agent core (R-166)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient

from riverbend.agent.model import ModelReply, ScriptedModel
from riverbend.api.app import create_app
from riverbend.config import EnvReport
from riverbend.domain.config import Settings
from riverbend.storage.engine import MEMORY_URL
from riverbend.voice import main as voice_main
from riverbend.voice.config import DEFAULT_PORT, VoiceSettings, default_models_dir
from riverbend.voice.errors import CallSetupFailed
from riverbend.voice.server import MAX_WEBSOCKET_BYTES
from tests.agent.conftest import MONDAY_7AM, SEED, MutableClock, no_sleep


def report(*, credentials: bool) -> EnvReport:
    return EnvReport(None, False, (), (), (), credentials)


def test_the_worker_gets_no_credentials_and_only_the_names_it_needs() -> None:
    environ = {
        "ANTHROPIC_API_KEY": "secret",  # pragma: allowlist secret - a fake value
        "ANTHROPIC_AUTH_TOKEN": "secret",
        "PATH": "/bin",
        "HOME": "/home/x",
        "RIVERBEND_VOICE_MODELS": "/models",
        "VOICE_SILENCE_MS": "800",
        "EDITOR": "vi",
    }
    assert voice_main.worker_environment(environ) == {
        "PATH": "/bin",
        "HOME": "/home/x",
        "RIVERBEND_VOICE_MODELS": "/models",
        "VOICE_SILENCE_MS": "800",
    }


def test_settings_default_and_read_the_environment() -> None:
    defaults = VoiceSettings.from_env({})
    assert defaults.models_dir == default_models_dir()
    assert (defaults.port, defaults.turns.silence_ms) == (DEFAULT_PORT, 700)
    custom = VoiceSettings.from_env(
        {
            "VOICE_SILENCE_MS": "900",
            "VOICE_MIN_UTTERANCE_MS": "200",
            "VOICE_PORT": "9000",
            "RIVERBEND_VOICE_MODELS": "/m",
        }
    )
    assert (custom.turns.silence_ms, custom.turns.min_utterance_ms) == (900, 200)
    assert (custom.port, custom.models_dir) == (9000, Path("/m"))


def test_the_detector_threshold_defaults_to_a_stricter_value_and_can_be_set() -> None:
    assert VoiceSettings.from_env({}).vad_threshold == 0.65  # Silero's own default is 0.5
    assert VoiceSettings.from_env({"VOICE_VAD_THRESHOLD": "0.8"}).vad_threshold == 0.8
    assert VoiceSettings.from_env({"VOICE_BARGE_IN_MS": "700"}).turns.barge_in_ms == 700


@pytest.mark.parametrize("bad", ["loud", "0.05", "0.99", "-1"])
def test_a_threshold_outside_the_sensible_range_is_refused_naming_the_variable(bad: str) -> None:
    with pytest.raises(ValueError, match="VOICE_VAD_THRESHOLD"):
        VoiceSettings.from_env({"VOICE_VAD_THRESHOLD": bad})


@pytest.mark.parametrize(
    "bad", [{"VOICE_SILENCE_MS": "fast"}, {"VOICE_SILENCE_MS": "5"}, {"VOICE_PORT": "80"}]
)
def test_a_nonsense_setting_is_refused_naming_the_variable(bad: dict[str, str]) -> None:
    with pytest.raises(ValueError, match=next(iter(bad))):
        VoiceSettings.from_env(bad)


def test_without_model_credentials_it_says_why_and_starts_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(voice_main, "load_env", lambda: report(credentials=False))
    served: list[object] = []
    assert voice_main.main([], serve=lambda *a, **k: served.append(a)) == 2
    assert "No model credentials" in capsys.readouterr().out
    assert served == []


def test_with_credentials_it_serves_on_loopback_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(voice_main, "load_env", lambda: report(credentials=True))
    monkeypatch.setattr(
        voice_main, "http_client", lambda url: TestClient(create_app(db_url=MEMORY_URL))
    )
    seen: dict[str, Any] = {}

    def serve(app: object, **options: Any) -> None:
        seen.update(options, app=app)

    assert voice_main.main(["--port", "9123"], serve=serve) == 0
    assert (seen["host"], seen["port"]) == ("127.0.0.1", 9123)
    assert seen["ws_max_size"] == MAX_WEBSOCKET_BYTES


def test_a_bad_setting_stops_the_start_with_a_message(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(voice_main, "load_env", lambda: report(credentials=True))
    monkeypatch.setenv("VOICE_SILENCE_MS", "fast")
    assert voice_main.main([], serve=lambda *a, **k: None) == 2
    assert "VOICE_SILENCE_MS" in capsys.readouterr().out


def test_a_call_gets_the_same_agent_core_as_the_text_cli(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = MutableClock(MONDAY_7AM)
    app = create_app(
        db_url=MEMORY_URL, clock=clock, settings=Settings(), seed_path=SEED, sleep=no_sleep
    )
    model = ScriptedModel([ModelReply(text="Happy to help. What kind of visit?")])
    monkeypatch.setattr(voice_main, "http_client", lambda url: TestClient(app))
    monkeypatch.setattr(voice_main, "anthropic_model", lambda name, environ: model)
    monkeypatch.setattr(voice_main, "SystemClock", lambda: clock)
    build = voice_main.agent_factory(None, None, 10)
    agent, greeting = build()
    assert greeting.startswith("Hello, this is the ")
    assert greeting.endswith(" scheduling assistant. How can I help?")
    assert agent.handle("I want to book a visit") == "Happy to help. What kind of visit?"
    agent.close()
    app.state.engine.dispose()


def test_an_unreachable_api_fails_the_call_setup_with_a_message_not_a_crash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route")

    down = httpx.Client(base_url="http://api.invalid", transport=httpx.MockTransport(refuse))
    monkeypatch.setattr(voice_main, "http_client", lambda url: down)
    monkeypatch.setattr(voice_main, "anthropic_model", lambda name, environ: ScriptedModel([]))
    with pytest.raises(CallSetupFailed, match="scheduling system is not available"):
        voice_main.agent_factory("http://api.invalid", None, 10)()
