"""The entry points of the helper scripts: each `main` is run, not just its helper functions."""

from __future__ import annotations

import io
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import check_conventions
import check_domain_coverage
import no_binary_files
import no_push_to_main
import pytest
import run_mutation

GOOD_BRANCH = "feature/123-add-thing"
GOOD_SUBJECT = "[123] Add the thing"


def test_conventions_branch_command(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(check_conventions, "current_branch", lambda: GOOD_BRANCH)
    assert check_conventions.main(["check_conventions.py", "branch"]) == 0
    monkeypatch.setattr(check_conventions, "current_branch", lambda: "oops")
    assert check_conventions.main(["check_conventions.py", "branch"]) == 1


def test_conventions_commit_msg_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(check_conventions, "current_branch", lambda: GOOD_BRANCH)
    message = tmp_path / "msg"
    message.write_text(f"{GOOD_SUBJECT}\n\nwhy\n", encoding="utf-8")
    assert check_conventions.main(["c", "commit-msg", str(message)]) == 0
    message.write_text("no number here\n", encoding="utf-8")
    assert check_conventions.main(["c", "commit-msg", str(message)]) == 1


def test_conventions_pull_request_check_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PR_BRANCH", GOOD_BRANCH)
    monkeypatch.setenv("PR_TITLE", GOOD_SUBJECT)
    monkeypatch.delenv("PR_ACTOR", raising=False)
    assert check_conventions.main(["c"]) == 0
    assert "conventions ok" in capsys.readouterr().out
    monkeypatch.setenv("PR_TITLE", "wrong title")
    assert check_conventions.main(["c"]) == 1
    monkeypatch.setenv("PR_BRANCH", "dependabot/uv/thing")
    monkeypatch.setenv("PR_ACTOR", "dependabot[bot]")
    assert check_conventions.main(["c"]) == 0
    assert "(exempt)" in capsys.readouterr().out


def coverage_xml(hits: int) -> str:
    return (
        "<coverage><packages><package><classes>"
        '<class filename="riverbend/domain/rules.py"><lines>'
        f'<line number="1" hits="{hits}" condition-coverage="100% (2/2)"/>'
        "</lines></class></classes></package></packages></coverage>"
    )


def domain_project(root: Path, *, listed: bool = True, pragma: str = "") -> Path:
    domain = root / "src" / "riverbend" / "domain"
    domain.mkdir(parents=True)
    (domain / "rules.py").write_text(f"x = 1{pragma}\n", encoding="utf-8")
    modules = '"src/riverbend/domain/rules.py"' if listed else ""
    (root / "pyproject.toml").write_text(
        f"[tool.riverbend.domain-coverage]\nmodules = [{modules}]\n", encoding="utf-8"
    )
    return root


@pytest.mark.parametrize(
    ("hits", "listed", "pragma", "expected"),
    [
        (1, True, "", 0),
        (0, True, "", 1),  # a line never executed
        (1, False, "", 1),  # a domain file missing from the list
        (1, True, "  # pragma: no cover", 1),  # excluded without a reason
        (1, True, "  # pragma: no cover - needs a live model", 0),
    ],
)
def test_domain_coverage_command(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    hits: int,
    listed: bool,
    pragma: str,
    expected: int,
) -> None:
    monkeypatch.chdir(domain_project(tmp_path, listed=listed, pragma=pragma))
    report = tmp_path / "coverage.xml"
    report.write_text(coverage_xml(hits), encoding="utf-8")
    assert check_domain_coverage.main(["c", str(report)]) == expected


def test_binary_file_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text, binary = tmp_path / "a.txt", tmp_path / "b.bin"
    text.write_text("plain", encoding="utf-8")
    binary.write_bytes(b"\x00\x01")
    assert no_binary_files.main(["c", str(text)]) == 0
    assert no_binary_files.main(["c", str(text), str(binary)]) == 1
    assert "looks binary" in capsys.readouterr().err


def test_push_guard_command(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PRE_COMMIT_REMOTE_BRANCH", "refs/heads/main")
    assert no_push_to_main.main() == 1
    assert "Refusing to push to main" in capsys.readouterr().err
    monkeypatch.setenv("PRE_COMMIT_REMOTE_BRANCH", "refs/heads/feature/1-x")
    assert no_push_to_main.main() == 0
    monkeypatch.delenv("PRE_COMMIT_REMOTE_BRANCH")
    monkeypatch.setattr("sys.stdin", io.StringIO("refs/heads/x a refs/heads/main b\n"))
    assert no_push_to_main.main() == 1
    monkeypatch.setattr("sys.stdin", io.StringIO("refs/heads/x a refs/heads/x b\n"))
    assert no_push_to_main.main() == 0


def test_mutation_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run_mutation, "domain_modules", lambda: [])
    assert run_mutation.main() == 0
    assert "nothing to mutate" in capsys.readouterr().out
    monkeypatch.setattr(run_mutation, "domain_modules", lambda: [Path("rules.py")])
    monkeypatch.setattr(run_mutation, "OUTPUT", tmp_path / "out" / "mutation.txt")
    calls: list[list[str]] = []

    def fake_run(command: list[str], **_: Any) -> SimpleNamespace:
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout="survivors: 2")

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert run_mutation.main() == 0
    assert [c[-2:] for c in calls] == [["mutmut", "run"], ["mutmut", "results"]]
    assert (tmp_path / "out" / "mutation.txt").read_text(encoding="utf-8") == "survivors: 2"
