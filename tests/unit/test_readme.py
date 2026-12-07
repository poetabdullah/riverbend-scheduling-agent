"""The README must run as written (R-77): its commands exist, its variables are documented."""

from __future__ import annotations

import json
import re
from datetime import date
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


# ----- the business facts it states ------------------------------------------------------------


def _clock(text: str) -> str:
    hour, minute = (int(part) for part in text.split(":"))
    return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"


def test_the_clinic_facts_in_the_readme_match_the_seed() -> None:
    seed = json.loads((ROOT / "data" / "seed.json").read_text(encoding="utf-8"))
    hospital = seed["hospital"]
    for fact in (hospital["name"], hospital["department"], hospital["phone"], hospital["timeZone"]):
        assert fact in README, fact
    for kind in seed["appointmentTypes"]:
        assert f"| {kind['name']} | {kind['durationMinutes']} minutes |" in README, kind
    hours = seed["officeHours"]
    for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"):
        opening = hours[day]
        said = (
            "closed"
            if opening is None
            else f"{_clock(opening['open'])} to {_clock(opening['close'])}"
        )
        assert f"| {day.capitalize()} | {said} |" in README, day
    closed = " and ".join(
        f"{d.day} {d:%B %Y}" for d in (date.fromisoformat(x) for x in hours["closedDates"])
    )
    assert f"Closed dates: {closed}." in README
    assert ", ".join(seed["insurance"]["acceptedPlans"]) in README


def test_the_default_rules_the_readme_states_are_the_ones_in_the_code() -> None:
    from riverbend.domain.config import Settings

    settings = Settings()
    assert f"at least {settings.min_notice_minutes} minutes from now" in README
    assert f"within {settings.booking_window_days} days" in README
    assert f"at most {settings.max_upcoming_per_patient} upcoming appointments" in README
    assert f"book at most {settings.max_bookings_per_session}" in README
    assert f"{settings.session_attempt_limit} failed attempts" in README.replace("three", "3")
    table = dict(re.findall(r"^\| `([A-Z][A-Z_]+)` \| `?([^`|]+?)`? \|", README, re.M))
    for name, field in (
        ("SLOT_CAPACITY", settings.slot_capacity),
        ("MIN_NOTICE_MINUTES", settings.min_notice_minutes),
        ("BOOKING_WINDOW_DAYS", settings.booking_window_days),
        ("MAX_UPCOMING_PER_PATIENT", settings.max_upcoming_per_patient),
        ("MAX_BOOKINGS_PER_SESSION", settings.max_bookings_per_session),
        ("GRANT_TTL_MINUTES", settings.grant_ttl_minutes),
        ("SESSION_ATTEMPT_LIMIT", settings.session_attempt_limit),
        ("GLOBAL_FAILURES_PER_MINUTE", settings.global_failures_per_minute),
    ):
        assert table[name] == str(field), name
    from riverbend.agent.state import DEFAULT_PENDING_TTL_MINUTES

    assert table["PENDING_TTL_MINUTES"] == str(DEFAULT_PENDING_TTL_MINUTES)  # an agent setting


def test_the_error_messages_the_readme_quotes_are_the_ones_the_cli_prints(tmp_path: Path) -> None:
    from riverbend.config import load_env

    def message(content: str | None) -> str:
        path = tmp_path / ".env"
        path.unlink(missing_ok=True)
        if content is not None:
            path.write_text(content, encoding="utf-8")
        text = load_env(path, {}).explain()
        return text.replace(str(path), ".env")

    printed = [
        message(None),  # no .env at all
        message("ANTHROPIC_API_KEY=\n"),  # the key line is empty
        message("ANTHROPIC_KEY=abc\n"),  # misnamed
    ]
    quoted = re.findall(r"`(No model credentials: [^`]+)`", README)
    assert len(quoted) == 3
    for quote in quoted:
        parts = [part.strip() for part in quote.split("...") if part.strip()]
        assert any(all(part in text for part in parts) for text in printed), quote
