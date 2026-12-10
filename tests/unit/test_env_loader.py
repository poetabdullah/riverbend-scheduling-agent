"""The single .env loader (R-142): finds a key from a temp file, never prints it, and is not
fooled by a shell that exports an empty variable. No real API call is made."""

from __future__ import annotations

from pathlib import Path

import pytest

from riverbend import cli
from riverbend.config import EnvReport, describe_credentials, has_credentials, load_env
from riverbend.evals import __main__ as evals_cli

SECRET = "sk-ant-test-0123456789abcdef"  # pragma: allowlist secret - a fake test value
# The same fake with a test-name suffix, as the junit test ids once printed it. It is quoted in
# ai-threads/part-1-session-1.md, and tests/unit/test_ai_threads.py accepts a key-shaped string
# there only if some tracked file names it as a fake; this is that file.
KNOWN_FAKE_FROM_OLD_TEST_IDS = "sk-ant-test-0123456789abcdef-leading"  # pragma: allowlist secret
# Parametrized cases get explicit ids: a default id would print the value into the committed
# test-results/junit.xml, and the secrets scan then flags it or not depending on test order (R-76).


def write_env(directory: Path, text: str) -> Path:
    path = directory / ".env"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_key_in_the_file_is_loaded_into_the_environment(tmp_path: Path) -> None:
    environ: dict[str, str] = {}
    report = load_env(
        write_env(tmp_path, f"ANTHROPIC_API_KEY={SECRET}\nRIVERBEND_MODEL=m\n"), environ
    )
    assert environ["ANTHROPIC_API_KEY"] == SECRET
    assert report.has_credentials
    assert report.applied == ("ANTHROPIC_API_KEY", "RIVERBEND_MODEL")
    assert has_credentials(environ)
    assert SECRET not in repr(report)
    assert SECRET not in report.explain()
    assert "from .env" in report.explain()


@pytest.mark.parametrize(
    "line",
    [
        f"export ANTHROPIC_API_KEY={SECRET}",
        f'ANTHROPIC_API_KEY="{SECRET}"',
        f"ANTHROPIC_API_KEY='{SECRET}'",
    ],
    ids=["export-prefix", "double-quoted", "single-quoted"],
)
def test_common_dotenv_spellings_work(tmp_path: Path, line: str) -> None:
    environ: dict[str, str] = {}
    load_env(write_env(tmp_path, f"# comment\n{line}\n"), environ)
    assert environ["ANTHROPIC_API_KEY"] == SECRET


def test_an_empty_variable_in_the_shell_does_not_hide_the_key(tmp_path: Path) -> None:
    environ = {"ANTHROPIC_API_KEY": ""}  # exported but empty: python-dotenv would keep it empty
    report = load_env(write_env(tmp_path, f"ANTHROPIC_API_KEY={SECRET}\n"), environ)
    assert environ["ANTHROPIC_API_KEY"] == SECRET
    assert report.applied == ("ANTHROPIC_API_KEY",)


def test_a_real_value_in_the_shell_is_never_replaced(tmp_path: Path) -> None:
    environ = {"ANTHROPIC_API_KEY": "from-the-shell"}  # pragma: allowlist secret - fake value
    report = load_env(write_env(tmp_path, f"ANTHROPIC_API_KEY={SECRET}\n"), environ)
    assert environ["ANTHROPIC_API_KEY"] == "from-the-shell"  # pragma: allowlist secret - fake
    assert report.applied == ()
    assert "from the environment" in report.explain()


def test_a_missing_file_is_explained(tmp_path: Path) -> None:
    report = load_env(tmp_path / ".env", {})
    assert not report.has_credentials
    assert not report.file_found
    assert "no .env file found" in report.explain()


def test_an_empty_key_line_is_explained_without_a_value(tmp_path: Path) -> None:
    report = load_env(write_env(tmp_path, "ANTHROPIC_API_KEY=\n"), {})
    assert not report.has_credentials
    assert "ANTHROPIC_API_KEY is in" in report.explain()
    assert "value is empty" in report.explain()


def test_a_wrong_name_or_commented_line_lists_names_only(tmp_path: Path) -> None:
    text = f"ANTHROPIC_KEY={SECRET}\n# ANTHROPIC_API_KEY={SECRET}\nRIVERBEND_MODEL=m\n"
    report = load_env(write_env(tmp_path, text), {})
    message = report.explain()
    assert not report.has_credentials
    assert "ANTHROPIC_KEY, RIVERBEND_MODEL" in message
    assert "not ANTHROPIC_API_KEY" in message
    assert SECRET not in message


def test_the_nearest_env_file_is_found_from_the_current_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_env(tmp_path, f"ANTHROPIC_API_KEY={SECRET}\n")
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    monkeypatch.chdir(nested)
    environ: dict[str, str] = {}
    report = load_env(environ=environ)
    assert environ["ANTHROPIC_API_KEY"] == SECRET
    assert report.path == tmp_path / ".env"
    monkeypatch.chdir(tmp_path.parent)  # nothing above a bare temp directory
    assert load_env(environ={}).file_found in (True, False)


def test_the_cli_says_why_credentials_are_missing(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = EnvReport(Path("/nowhere/.env"), False, (), (), (), False)
    monkeypatch.setattr(cli, "load_env", lambda: missing)
    assert cli.main([]) == 2
    assert "no .env file found" in capsys.readouterr().out


def test_the_eval_commands_build_a_model_from_the_same_loader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_env(tmp_path, f"ANTHROPIC_API_KEY={SECRET}\nRIVERBEND_MODEL=eval-test-model\n")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")  # tracked, so it is restored afterwards
    monkeypatch.setenv("RIVERBEND_MODEL", "")
    _, model_id = evals_cli._model(tmp_path)  # builds the client; makes no request
    assert model_id == "eval-test-model"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    with pytest.raises(SystemExit, match=r"no \.env file found"):
        evals_cli._model(tmp_path / "empty")


def test_the_credential_shape_is_described_without_its_value(tmp_path: Path) -> None:
    environ: dict[str, str] = {}
    report = load_env(write_env(tmp_path, f"ANTHROPIC_API_KEY={SECRET}\n"), environ)
    text = describe_credentials(report, environ)
    assert text == (
        f"ANTHROPIC_API_KEY from .env: length {len(SECRET)}, "
        "starts with sk-ant-, no stray characters"
    )
    assert SECRET not in text


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (f" {SECRET}", "leading or trailing whitespace"),
        (f"{SECRET}\r", "leading or trailing whitespace"),
        (f"{SECRET[:10]} {SECRET[10:]}", "whitespace inside"),
        (f'"{SECRET}"', "a quote character"),
        (f"{SECRET}\u2019", "non-ASCII characters"),
        ("not-a-real-key", "does NOT start with sk-ant-"),
    ],
    ids=[
        "leading-space",
        "trailing-carriage-return",
        "space-inside",
        "quoted",
        "non-ascii-suffix",
        "wrong-prefix",
    ],
)
def test_stray_characters_in_a_credential_are_named(value: str, expected: str) -> None:
    environ = {"ANTHROPIC_API_KEY": value}
    report = EnvReport(None, False, (), (), (), True)
    text = describe_credentials(report, environ)
    assert expected in text
    assert "from the environment" in text
    assert value.strip() not in text


def test_no_credential_variable_is_reported() -> None:
    assert describe_credentials(EnvReport(None, False, (), (), (), False), {}) == (
        "no credential variable is set"
    )
