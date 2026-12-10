"""The parts of the voice smoke check that run without the speech models."""

from __future__ import annotations

from pathlib import Path

import pytest
from voice_smoke import Report, main, models_missing_message


def test_a_run_passes_only_if_every_check_passed(capsys: pytest.CaptureFixture[str]) -> None:
    report = Report()
    assert report.check("the page loads", True)
    assert report.passed
    assert not report.check("the worker reported ready", False, "no rate")
    assert not report.passed
    assert report.failed == ["the worker reported ready"]
    out = capsys.readouterr().out
    assert "ok   the page loads" in out
    assert "FAIL the worker reported ready (no rate)" in out


def test_the_message_for_missing_models_names_the_folder_and_the_command() -> None:
    message = models_missing_message(Path("/somewhere/models"))
    assert "/somewhere/models" in message
    assert "make voice-models" in message


def test_without_the_models_the_check_stops_with_advice_and_exit_code_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("RIVERBEND_VOICE_MODELS", str(tmp_path))
    assert main() == 2
    assert "make voice-models" in capsys.readouterr().out
