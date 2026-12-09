"""The wiring `make chat` really uses: the in-process API, the default seed and database, the
model client, the `--api-url` client and the PENDING_TTL_MINUTES setting (R-08, R-31, R-142)."""

from __future__ import annotations

import dataclasses
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx2 as httpx
import pytest

from riverbend import cli
from riverbend.agent import factory
from riverbend.agent.model import ScriptedModel
from riverbend.agent.state import DEFAULT_PENDING_TTL_MINUTES
from riverbend.clock import FixedClock
from riverbend.config import EnvReport
from riverbend.domain.verification import AttemptTracker

WITH_KEY = EnvReport(None, True, ("ANTHROPIC_API_KEY",), (), (), True)
FAKE_KEY = "sk-ant-not-a-real-key-0000"  # pragma: allowlist secret - a fake, never sent anywhere
MONDAY_7AM = datetime.fromisoformat("2026-12-07T14:00:00+00:00")


def stand_in_for_the_system_clock(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The suite forbids reading real time. The default wiring asks for a SystemClock, so the
    class (not its guard) is swapped for a fixed one in both places it is requested."""
    asked: list[str] = []

    def fixed_for(place: str) -> Any:
        def build() -> FixedClock:
            asked.append(place)
            return FixedClock(MONDAY_7AM)

        return build

    monkeypatch.setattr("riverbend.cli.SystemClock", fixed_for("cli"))
    monkeypatch.setattr("riverbend.api.app.SystemClock", fixed_for("api"))
    return asked


@pytest.mark.parametrize(
    ("raw", "minutes"),
    [
        (None, DEFAULT_PENDING_TTL_MINUTES),
        ("", DEFAULT_PENDING_TTL_MINUTES),
        ("  ", DEFAULT_PENDING_TTL_MINUTES),
        ("1", 1),
        (" 25 ", 25),
    ],
)
def test_the_pending_wait_comes_from_the_environment_or_defaults(
    raw: str | None, minutes: int
) -> None:
    environ = {} if raw is None else {"PENDING_TTL_MINUTES": raw}
    assert factory.pending_ttl_minutes(environ) == minutes


@pytest.mark.parametrize("raw", ["0", "-3", "abc", "2.5", "1e3"])
def test_a_bad_pending_wait_is_refused_with_a_clear_message(
    raw: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(ValueError, match="at least 1"):
        factory.pending_ttl_minutes({"PENDING_TTL_MINUTES": raw})
    monkeypatch.setattr(cli, "load_env", lambda: WITH_KEY)
    monkeypatch.setenv("PENDING_TTL_MINUTES", raw)
    assert cli.main([], model=ScriptedModel([])) == 2
    assert "PENDING_TTL_MINUTES must be a whole number" in capsys.readouterr().out


def test_the_configured_wait_reaches_the_agent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen: dict[str, Any] = {}
    real = cli.Agent  # type: ignore[attr-defined]  # imported into cli, not re-exported

    def spy(*args: Any, **kwargs: Any) -> Any:
        seen.update(kwargs)
        return real(*args, **kwargs)

    stand_in_for_the_system_clock(monkeypatch)
    monkeypatch.setattr(cli, "load_env", lambda: WITH_KEY)
    monkeypatch.setattr("riverbend.cli.Agent", spy)
    monkeypatch.setenv("PENDING_TTL_MINUTES", "3")
    monkeypatch.setenv("RIVERBEND_DB_PATH", str(tmp_path / "ttl.db"))
    cli.main([], read=lambda _p: "quit", write=lambda _t: None, model=ScriptedModel([]))
    assert seen["pending_ttl_minutes"] == 3


def test_the_default_wiring_starts_the_real_api_with_the_default_seed_and_a_database_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """No injected client or model: what `make chat` does, except that the model client is only
    built (it makes no request), the database is in a temporary directory and nothing is typed."""
    database = tmp_path / "chat.db"
    asked = stand_in_for_the_system_clock(monkeypatch)
    monkeypatch.setattr(cli, "load_env", lambda: WITH_KEY)
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)
    monkeypatch.setenv("RIVERBEND_DB_PATH", str(database))
    monkeypatch.delenv("RIVERBEND_SEED_PATH", raising=False)
    monkeypatch.delenv("PENDING_TTL_MINUTES", raising=False)
    printed: list[str] = []
    code = cli.main([], read=lambda _prompt: "quit", write=printed.append)
    assert code == 0
    assert printed[0] == (
        "Hello, this is the Riverbend General Hospital scheduling assistant. How can I help?"
    )
    assert database.exists()  # the in-process API created its SQLite file
    assert sorted(asked) == ["api", "cli"]  # both the chat and its API default to the system clock


def test_the_api_url_option_builds_a_plain_client_for_that_address() -> None:
    client = factory.http_client("http://scheduling.example.test:8123")
    assert isinstance(client, httpx.Client)
    assert str(client.base_url).startswith("http://scheduling.example.test:8123")
    client.close()


def test_the_client_waits_longer_than_the_longest_delay_the_api_can_impose() -> None:
    default = next(
        f.default for f in dataclasses.fields(AttemptTracker) if f.name == "max_delay_seconds"
    )
    assert isinstance(default, float)
    longest: float = default
    client = factory.http_client("http://scheduling.example.test:8123")
    assert client.timeout.read is not None
    assert client.timeout.read > longest
    client.close()


def test_an_api_that_cannot_be_reached_is_reported_and_the_chat_stops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    monkeypatch.setattr(cli, "load_env", lambda: WITH_KEY)
    stand_in_for_the_system_clock(monkeypatch)
    down = httpx.Client(transport=httpx.MockTransport(refuse), base_url="http://down.test")
    printed: list[str] = []
    code = cli.main([], write=printed.append, http=down, model=ScriptedModel([]))
    assert code == 1
    assert printed == [
        "The scheduling system is not available: The scheduling system is not reachable."
    ]
