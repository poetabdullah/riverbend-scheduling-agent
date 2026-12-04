import pytest
from check_conventions import (
    branch_number,
    check_branch,
    check_commit_message,
    check_pull_request,
    check_subject,
    commit_message_subject,
    is_exempt,
)


@pytest.mark.parametrize(
    "branch",
    [
        "feature/012-booking-prepare-commit",
        "fix/003-off-by-one",
        "chore/007-bump-deps",
        "docs/002-readme",
        "ci/001-pr-workflow",
        "feature/100-" + "a" * 40,
    ],
)
def test_valid_branches(branch: str) -> None:
    assert check_branch(branch) == []


@pytest.mark.parametrize(
    "branch",
    [
        "main",
        "feature/booking",
        "feature/012",
        "feature/012-",
        "feature/12-two-digits",
        "feature/0012-four-digits",
        "Feature/012-x",
        "feat/012-x",
        "feature/012-Booking",
        "feature/012-two--dashes",
        "feature/012-trailing-",
        "feature/012-under_score",
        "feature/abc-012",
        "fix/\u0660\u0660\u0662-arabic-indic-digits",
        "feature/012-" + "a" * 41,
    ],
)
def test_invalid_branches(branch: str) -> None:
    assert check_branch(branch) != []


def test_branch_number_extracts_number() -> None:
    assert branch_number("ci/001-pr-workflow") == "001"
    assert branch_number("nope") is None


@pytest.mark.parametrize(
    "subject",
    [
        "[012] Add prepare/commit gate for bookings",
        "[001] Fix off-by-one at closing time",
        "[005] Embed the seed hash",
        "[005] Bring the clock under test",
        "[099] " + "A" * 66,
    ],
)
def test_valid_subjects(subject: str) -> None:
    assert check_subject(subject, number=subject[1:4]) == []


@pytest.mark.parametrize(
    ("subject", "fragment"),
    [
        ("Add gate", "expected"),
        ("[12] Add gate", "expected"),
        ("[#12] Add gate", "expected"),
        ("[012]Add gate", "expected"),
        ("[012] add gate", "capital"),
        ("[012] Added gate", "imperative"),
        ("[012] Adding gate", "imperative"),
        ("[012] Add gate.", "period"),
        ("[012] " + "A" * 67, "max 72"),
        ("[013] Add gate", "differs"),
        ("[012] ", "expected"),
        ("", "expected"),
    ],
)
def test_invalid_subjects(subject: str, fragment: str) -> None:
    errors = check_subject(subject, number="012")
    assert any(fragment in error for error in errors), errors


def test_pull_request_ok() -> None:
    assert check_pull_request("ci/001-pr-workflow", "[001] Add CI") == []


def test_pull_request_collects_all_violations() -> None:
    assert len(check_pull_request("bad-branch", "no number here")) >= 2


def test_pull_request_title_number_must_match_branch() -> None:
    errors = check_pull_request("ci/001-x", "[002] Add CI")
    assert any("differs" in error for error in errors)


@pytest.mark.parametrize(
    ("branch", "actor", "exempt"),
    [
        ("dependabot/uv/pytest-9", "dependabot[bot]", True),
        ("dependabot/uv/pytest-9", "", False),
        ("dependabot/uv/pytest-9", "someone", False),
        ("ci/001-x", "dependabot[bot]", False),
        ("ci/001-x", "someone", False),
        ("dependabotx/1", "dependabot[bot]", False),
    ],
)
def test_exemption_needs_both_branch_and_bot(branch: str, actor: str, exempt: bool) -> None:
    assert is_exempt(branch, actor) is exempt


def test_exempt_pull_request_skips_checks() -> None:
    assert check_pull_request("dependabot/uv/x", "Bump x", "dependabot[bot]") == []


def test_spoofed_dependabot_branch_is_still_checked() -> None:
    assert check_pull_request("dependabot/uv/x", "whatever", "someone") != []


@pytest.mark.parametrize(
    ("message", "subject"),
    [
        ("[001] Add thing\n\nbody", "[001] Add thing"),
        ("# comment\n\n[001] Add thing\n", "[001] Add thing"),
        ("\n\n", ""),
    ],
)
def test_commit_message_subject(message: str, subject: str) -> None:
    assert commit_message_subject(message) == subject


def test_commit_message_checked_against_branch_number() -> None:
    assert check_commit_message("[001] Add thing\n\nwhy", "ci/001-x") == []
    assert check_commit_message("[002] Add thing", "ci/001-x") != []
    assert check_commit_message("[002] Add thing", "main") == []
    assert check_commit_message("wip", "ci/001-x") != []


@pytest.mark.parametrize(
    "message",
    ["Merge branch 'main' into ci/001-x", "fixup! [001] Add thing", "squash! [001] Add thing"],
)
def test_working_history_commits_are_exempt(message: str) -> None:
    assert check_commit_message(message, "ci/001-x") == []


def test_non_ascii_digits_are_rejected_in_titles() -> None:
    assert check_subject("[\u0660\u0660\u0662] Add thing") != []


def test_local_branch_mode_rejects_main_and_accepts_numbered_branches() -> None:
    # main() reads the real branch; the underlying check is what the hook relies on
    assert check_branch("main") != []
    assert check_branch("ci/003-test-framework") == []
