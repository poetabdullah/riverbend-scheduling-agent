"""The README must run as written (R-77): its commands exist, its variables are documented."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
MAKEFILE = (ROOT / "Makefile").read_text(encoding="utf-8")
TARGETS = set(re.findall(r"^([a-z][a-z-]*):", MAKEFILE, re.M))


def test_it_gives_prerequisites_setup_one_run_command_and_one_test_command() -> None:
    for heading in (
        "## Prerequisites",
        "## Setup",
        "## Run",
        "## Test",
        "## Environment variables",
    ):
        assert heading in README
    assert "make setup" in README
    assert "make chat" in README
    assert "make ci" in README
    assert "cp .env.example .env" in README


def test_every_make_command_it_shows_exists() -> None:
    shown = set(re.findall(r"\bmake ([a-z][a-z-]*)", README))
    assert {"setup", "chat", "run-api", "ci", "test"} <= shown
    assert shown <= TARGETS, shown - TARGETS


def test_the_documented_cli_flag_exists() -> None:
    assert "--api-url" in README
    assert "--api-url" in (ROOT / "src" / "riverbend" / "cli.py").read_text(encoding="utf-8")


def test_every_documented_variable_is_in_the_env_example_and_vice_versa() -> None:
    table = set(re.findall(r"^\| `([A-Z][A-Z_]+)` \|", README, re.M))
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    declared = set(re.findall(r"^#? ?([A-Z][A-Z_]+)=", example, re.M))
    assert table == declared, table ^ declared


def test_every_variable_the_code_reads_is_documented() -> None:
    read: set[str] = set()
    for path in (ROOT / "src").rglob("*.py"):
        read |= set(re.findall(r'environ(?:\.get)?\(?\[?"([A-Z][A-Z_]+)"', path.read_text("utf-8")))
    env_py = (ROOT / "src" / "riverbend" / "api" / "env.py").read_text(encoding="utf-8")
    read |= set(re.findall(r'"([A-Z][A-Z_]+)": "[a-z_]+"', env_py))
    documented = set(re.findall(r"^\| `([A-Z][A-Z_]+)` \|", README, re.M))
    undocumented = {
        name for name in read if name not in documented and name != "ANTHROPIC_AUTH_TOKEN"
    }
    assert undocumented == set(), undocumented


def test_every_document_it_links_exists() -> None:
    links = re.findall(r"\]\(([^)#]+?)\)", README)
    local = [link for link in links if not link.startswith("http")]
    assert local
    for link in local:
        assert (ROOT / link).exists(), link


def test_the_assignment_documents_exist_and_are_not_skeletons() -> None:
    for name in ("ARCHITECTURE", "API", "ASSUMPTIONS", "REQUIREMENTS", "TESTING"):
        text = (ROOT / "docs" / f"{name}.md").read_text(encoding="utf-8")
        assert "TODO" not in text, name
        assert len(text) > 1500, name


def test_the_code_alphabet_is_described_the_same_way_everywhere() -> None:
    from riverbend.domain.verification import CODE_ALPHABET

    left_out = sorted(set("ILOU"))
    assert not set(left_out) & set(CODE_ALPHABET)
    assert len(CODE_ALPHABET) == 32
    api = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    assumptions = (ROOT / "docs" / "ASSUMPTIONS.md").read_text(encoding="utf-8")
    assert "without `I`, `L`, `O` and `U`" in api
    assert "without `I`, `L`, `O` and `U`" in assumptions
    assert "SGPM-HB10" in api  # the documented example is valid under that alphabet
    assert set("SGPMHB10") <= set(CODE_ALPHABET)
