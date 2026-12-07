"""Files outside src/ and tests/ get checked too: scripts import, shell scripts parse, every make
target expands, workflows pin their actions and pre-commit hooks point at files that exist."""

from __future__ import annotations

import importlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = sorted((ROOT / "scripts").glob("*.py"))
SHELL = [ROOT / "scripts" / "pre_push_ci.sh", ROOT / ".claude" / "hooks" / "format.sh"]
MAKEFILE = (ROOT / "Makefile").read_text(encoding="utf-8")
TARGETS = sorted(set(re.findall(r"^([a-z][a-z-]*):", MAKEFILE, re.M)))


def test_the_scripts_directory_is_not_empty() -> None:
    assert len(SCRIPTS) >= 6
    assert "live_smoke" in {p.stem for p in SCRIPTS}


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_every_script_imports_cleanly(script: Path) -> None:
    importlib.import_module(script.stem)  # scripts/ is on the test path; a broken import fails here


@pytest.mark.parametrize("script", SHELL, ids=lambda p: p.name)
def test_shell_scripts_parse(script: Path) -> None:
    assert script.exists()
    bash = shutil.which("bash")
    assert bash is not None
    subprocess.run([bash, "-n", str(script)], check=True, capture_output=True)


def test_the_makefile_has_the_documented_targets() -> None:
    for target in (
        "setup", "fmt", "lint", "typecheck", "test", "test-fast", "build-smoke", "lock-check", "ci",
        "smoke-live", "record-cassettes", "transcripts", "evals-live", "live-all", "chat",
        "run-api",
    ):  # fmt: skip
        assert target in TARGETS


@pytest.mark.parametrize("target", TARGETS)
def test_every_make_target_expands_without_running(target: str) -> None:
    make = shutil.which("make")
    assert make is not None
    done = subprocess.run(
        [make, "-n", target], cwd=ROOT, capture_output=True, text=True, check=False, timeout=60
    )
    assert done.returncode == 0, done.stderr


def test_every_workflow_action_is_pinned_to_a_full_commit() -> None:
    workflows = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
    assert workflows
    for workflow in workflows:
        for line in workflow.read_text(encoding="utf-8").splitlines():
            match = re.search(r"uses:\s*(\S+)", line)
            if match and not match.group(1).startswith("./"):
                assert re.search(r"@[0-9a-f]{40}$", match.group(1)), (
                    f"{workflow.name}: {line.strip()}"
                )


def test_pre_commit_hooks_point_at_files_that_exist() -> None:
    config = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    referenced = set(re.findall(r"(scripts/[A-Za-z0-9_./-]+\.(?:py|sh))", config))
    assert referenced
    for path in referenced:
        assert (ROOT / path).exists(), path


def test_the_claude_settings_are_valid_json_with_the_costly_targets_gated() -> None:
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    asked = " ".join(settings["permissions"]["ask"])
    for target in ("evals-live", "smoke-live", "record-cassettes", "live-all"):
        assert f"make {target}" in asked


def test_test_results_hold_junit_xml_and_a_coverage_summary() -> None:
    results = ROOT / "test-results"
    junit = (results / "junit.xml").read_text(encoding="utf-8")
    assert "<testsuite" in junit
    assert 'failures="0"' in junit
    assert "<coverage" in (results / "coverage.xml").read_text(encoding="utf-8")
    assert "TOTAL" in (results / "coverage-summary.txt").read_text(encoding="utf-8")


def test_the_ai_threads_folder_exists_for_the_session_exports() -> None:
    folder = ROOT / "ai-threads"
    assert folder.is_dir()
    assert (folder / "README.md").exists()


def test_no_secret_or_scratch_file_is_tracked() -> None:
    git = shutil.which("git")
    assert git is not None
    tracked = subprocess.run(
        [git, "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    forbidden = [
        name
        for name in tracked
        if name == ".env"
        or (name.startswith(".env.") and name != ".env.example")
        or name.startswith(".local/")
        or name.endswith((".pem", ".key"))
    ]
    assert forbidden == []
    assert ".env.example" in tracked
