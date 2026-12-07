"""The mutation script: it runs mutmut through uv on 3.14, and reports a kill rate (R-159)."""

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
import run_mutation
from run_mutation import domain_modules, kill_rate, not_checked, summary

STATS = {
    "killed": 90, "survived": 8, "total": 100, "no_tests": 1, "skipped": 0,
    "suspicious": 0, "timeout": 1, "check_was_interrupted_by_user": 0, "segfault": 0,
}  # fmt: skip


def test_no_modules_when_directory_is_missing_or_empty(tmp_path: Path) -> None:
    assert domain_modules(tmp_path / "absent") == []
    (tmp_path / "__init__.py").write_text("")
    assert domain_modules(tmp_path) == []


def test_modules_exclude_init_and_are_sorted(tmp_path: Path) -> None:
    for name in ["b.py", "a.py", "__init__.py"]:
        (tmp_path / name).write_text("")
    assert [p.name for p in domain_modules(tmp_path)] == ["a.py", "b.py"]


def test_the_kill_rate_is_killed_over_the_mutants_the_tests_were_run_against() -> None:
    assert kill_rate(STATS) == 90 / 99  # killed + survived + timeout; the uncovered one is out
    assert kill_rate({"killed": 9, "survived": 1, "total": 15, "no_tests": 5}) == 0.9
    assert kill_rate({"killed": 9, "survived": 1, "total": 40, "skipped": 30}) == 0.9


def test_a_run_that_checked_nothing_has_no_kill_rate_not_zero() -> None:
    """mutmut generated 782 mutants and stopped before running a test: that is not 0%."""
    assert kill_rate({"killed": 0, "survived": 0, "total": 782}) is None
    assert not_checked({"killed": 0, "survived": 0, "total": 782}) == 782
    assert "kill rate: n/a" in summary({"killed": 0, "survived": 0, "total": 782}, "")


def test_the_summary_states_the_rate_and_lists_the_survivors() -> None:
    text = summary(STATS, "    scheduling.x_open__mutmut_3: survived\n")
    assert "kill rate: 90.9%" in text
    assert "mutants: 100  killed: 90  survived: 8" in text
    assert "not checked: 0" in text
    assert "scheduling.x_open__mutmut_3: survived" in text
    assert "survivors (mutants no test caught):\n  none" in summary(STATS, "")


class FakeUv:
    """Stands in for `uv run ... mutmut`: records each command and writes mutmut's statistics."""

    def __init__(
        self, stats_file: Path, *, fail_export: bool = False, fail_run: bool = False
    ) -> None:
        self.calls: list[list[str]] = []
        self.stats_file = stats_file
        self.fail_export = fail_export
        self.fail_run = fail_run

    def __call__(self, command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append(command)
        subcommand = command[-1]
        if subcommand == "export-cicd-stats" and not self.fail_export:
            self.stats_file.parent.mkdir(parents=True, exist_ok=True)
            self.stats_file.write_text(json.dumps(STATS), encoding="utf-8")
        failing = {"export-cicd-stats": self.fail_export, "run": self.fail_run}
        code = 1 if failing.get(subcommand) else 0
        out = "    scheduling.x_open__mutmut_3: survived\n" if subcommand == "results" else ""
        return subprocess.CompletedProcess(command, code, stdout=out, stderr="")


@pytest.fixture
def inside(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "src" / "riverbend" / "domain").mkdir(parents=True)
    (tmp_path / "src" / "riverbend" / "domain" / "rules.py").write_text("")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(run_mutation, "DOMAIN_DIR", Path("src/riverbend/domain"))
    return tmp_path


def test_it_runs_mutmut_through_uv_on_3_14_and_writes_the_kill_rate(
    inside: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeUv(inside / "mutants" / "mutmut-cicd-stats.json")
    monkeypatch.setattr(subprocess, "run", fake)
    assert run_mutation.main() == 0
    prefix = ["uv", "run", "--isolated", "--python", "3.14", "mutmut"]
    assert [call[-1] for call in fake.calls] == ["run", "export-cicd-stats", "results"]
    assert all(call[:-1] == prefix for call in fake.calls)  # never a bare `mutmut`
    report = (inside / "test-results" / "mutation.txt").read_text(encoding="utf-8")
    assert "kill rate: 90.9%" in report
    assert "scheduling.x_open__mutmut_3: survived" in report
    assert "kill rate: 90.9%" in capsys.readouterr().out


def test_it_fails_loudly_when_mutmut_produced_no_statistics(
    inside: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeUv(inside / "mutants" / "mutmut-cicd-stats.json", fail_export=True)
    monkeypatch.setattr(subprocess, "run", fake)
    assert run_mutation.main() == 1
    assert "no statistics" in capsys.readouterr().err
    assert not (inside / "test-results" / "mutation.txt").exists()


def test_it_has_nothing_to_do_without_domain_modules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(run_mutation, "DOMAIN_DIR", Path("nothing"))
    assert run_mutation.main() == 0
    assert "nothing to mutate" in capsys.readouterr().out


def test_a_run_that_fails_reports_no_kill_rate_and_writes_no_report(
    inside: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeUv(inside / "mutants" / "mutmut-cicd-stats.json", fail_run=True)
    monkeypatch.setattr(subprocess, "run", fake)
    assert run_mutation.main() == 1
    assert [call[-1] for call in fake.calls] == ["run"]  # it did not go on to export statistics
    assert "mutmut run failed with exit code 1; no kill rate" in capsys.readouterr().err
    assert not (inside / "test-results" / "mutation.txt").exists()


def test_the_kill_rate_in_the_docs_is_the_one_in_the_committed_report() -> None:
    root = Path(__file__).resolve().parents[2]
    report = (root / "test-results" / "mutation.txt").read_text(encoding="utf-8")
    docs = (root / "docs" / "TESTING.md").read_text(encoding="utf-8")
    rate = next(line for line in report.splitlines() if line.startswith("kill rate:"))
    found = {
        key: int(value) for key, value in re.findall(r"(mutants|killed|survived):\s+(\d+)", report)
    }
    assert f"a kill rate of {rate.removeprefix('kill rate: ')}" in docs
    assert (
        f"made {found['mutants']} mutants: **{found['killed']} killed, {found['survived']} survived"
        in docs
    )
    survivors = [line for line in report.splitlines() if line.endswith(": survived")]
    assert len(survivors) == found["survived"]  # the list is complete, not a sample
