import pytest

from riverbend import cli
from riverbend.cli import build_parser, main
from riverbend.config import EnvReport

NO_ENV = EnvReport(None, False, (), (), (), False)


def test_help_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        build_parser().parse_args(["--help"])
    assert info.value.code == 0
    out = capsys.readouterr().out
    assert "--api-url" in out
    assert "--model" in out


def test_main_explains_a_missing_key_instead_of_crashing(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "load_env", lambda: NO_ENV)  # never read a real .env in a test
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    assert main([]) == 2
    assert "no .env file found" in capsys.readouterr().out
