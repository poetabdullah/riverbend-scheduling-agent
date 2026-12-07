"""The live smoke script, run end to end with a scripted model instead of the real one."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import anthropic
import live_smoke
import pytest

from riverbend.agent.model import (
    ModelError,
    ModelFailure,
    ModelReply,
    ScriptedModel,
    Usage,
    call,
    say,
)
from riverbend.clock import FixedClock
from riverbend.config import EnvReport
from tests.agent.conftest import pending_id

SEED = Path(__file__).resolve().parents[2] / "data" / "seed.json"
MONDAY = FixedClock(datetime.fromisoformat("2026-12-07T14:00:00+00:00"))


FIND = call("find_slots", type="follow-up", when="next week afternoon", next_range=False)
PREPARE = call(
    "prepare_booking", type="follow-up", slot="s1", name="Jordan Smith", date_of_birth="1985-03-04"
)


def commit(messages: list[dict[str, Any]]) -> ModelReply:
    return call("commit_pending", pending_id=pending_id(messages))


def booking(cached: int = 2500) -> ScriptedModel:
    return ScriptedModel(
        [
            ModelReply(tool_calls=FIND.tool_calls, usage=Usage(2600, 30, 0, cached)),
            ModelReply("Here are some times.", usage=Usage(150, 20, cached, 0)),
            PREPARE,
            say("Shall I book the first one for Jordan Smith?"),
            commit,
            say("You're booked."),
        ]
    )  # fmt: skip


def test_the_script_reports_every_model_call_and_a_result(tmp_path: Path) -> None:
    lines: list[str] = []
    booked = live_smoke.run_smoke(booking(), "test-model", MONDAY, SEED, tmp_path, lines.append)
    text = "\n".join(lines)
    assert booked is True
    assert lines[0] == "model id: test-model"
    assert "call 1: input=2600 output=30 cache_read=0 cache_write=2500" in text
    assert "call 2: input=150 output=20 cache_read=2500 cache_write=0" in text
    assert "totals over 6 calls" in text
    assert "events: ['flow_started', 'flow_completed']" in text
    assert "Jordan Smith" not in text.split("stored appointments:")[1].split("\n")[0]


def test_an_unfinished_booking_is_reported_as_a_failure(tmp_path: Path) -> None:
    script = ScriptedModel([say("Hello."), say("Still here."), say("Bye.")])
    assert live_smoke.run_smoke(script, "m", MONDAY, SEED, tmp_path, lambda _t: None) is False


def test_main_prints_and_saves_the_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    found = EnvReport(tmp_path / ".env", True, ("ANTHROPIC_API_KEY",), (), (), True)
    monkeypatch.setattr(live_smoke, "load_env", lambda _path: found)
    monkeypatch.setattr(live_smoke, "AnthropicModel", lambda _client, _model: booking())
    monkeypatch.setattr(anthropic, "Anthropic", lambda: object())
    monkeypatch.setattr(live_smoke, "SystemClock", lambda: MONDAY)
    monkeypatch.setattr(live_smoke, "OUTPUT", tmp_path / "out" / "smoke.txt")
    assert live_smoke.main() == 0
    printed = capsys.readouterr().out
    saved = (tmp_path / "out" / "smoke.txt").read_text(encoding="utf-8")
    assert "RESULT: success" in printed
    # The key's shape (length, prefix) is shown on the terminal only, never saved.
    terminal_only = [line for line in printed.splitlines() if "(not saved)" in line]
    assert len(terminal_only) == 1
    assert terminal_only[0].startswith("credentials (not saved): ")
    kept = [line for line in printed.splitlines() if "(not saved)" not in line]
    assert saved.rstrip("\n").splitlines() == kept
    assert "credentials: found" in saved
    assert "length" not in saved


def test_main_explains_missing_credentials_and_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = EnvReport(tmp_path / ".env", False, (), (), (), False)
    monkeypatch.setattr(live_smoke, "load_env", lambda _path: missing)
    assert live_smoke.main() == 2
    assert "no .env file found" in capsys.readouterr().out


def test_a_failing_model_call_is_printed_with_its_details(tmp_path: Path) -> None:
    failure = ModelFailure("BadRequestError", 400, "invalid_request_error", "bad schema", "req_9")

    def boom(_: list[dict[str, Any]]) -> ModelReply:
        raise ModelError("failed", failure)

    lines: list[str] = []
    booked = live_smoke.run_smoke(
        ScriptedModel([boom, boom, boom]), "m", MONDAY, SEED, tmp_path, lines.append
    )
    assert booked is False
    errors = [line for line in lines if "MODEL ERROR" in line]
    assert len(errors) == 3
    assert (
        "BadRequestError status=400 type=invalid_request_error request_id=req_9: bad schema"
        in errors[0]
    )
