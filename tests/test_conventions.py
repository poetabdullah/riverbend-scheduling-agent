import pytest
from check_conventions import (
    branch_issue,
    check_branch,
    check_pull_request,
    check_subject,
    is_exempt,
)


@pytest.mark.parametrize(
    "branch",
    [
        "feature/12-booking-prepare-commit",
        "fix/3-off-by-one",
        "chore/7-bump-deps",
        "docs/2-readme",
        "ci/1-pr-workflow",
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
        "feature/12",
        "feature/12-",
        "Feature/12-x",
        "feat/12-x",
        "feature/12-Booking",
        "feature/12-two--dashes",
        "feature/12-trailing-",
        "feature/12-under_score",
        "feature/x-12",
        "feature/12-" + "a" * 41,
    ],
)
def test_invalid_branches(branch: str) -> None:
    assert check_branch(branch) != []


def test_branch_issue_extracts_number() -> None:
    assert branch_issue("ci/1-pr-workflow") == "1"
    assert branch_issue("nope") is None


@pytest.mark.parametrize(
    "subject",
    [
        "[#12] Add prepare/commit gate for bookings",
        "[#1] Fix off-by-one at closing time",
        "[#5] Embed the seed hash",
        "[#5] Bring the clock under test",
        "[#99] " + "A" * 66,
    ],
)
def test_valid_subjects(subject: str) -> None:
    assert check_subject(subject, issue=subject[2 : subject.index("]")]) == []


@pytest.mark.parametrize(
    ("subject", "fragment"),
    [
        ("Add gate", "expected"),
        ("[12] Add gate", "expected"),
        ("[#12]Add gate", "expected"),
        ("[#12] add gate", "capital"),
        ("[#12] Added gate", "imperative"),
        ("[#12] Adding gate", "imperative"),
        ("[#12] Add gate.", "period"),
        ("[#12] " + "A" * 67, "max 72"),
        ("[#13] Add gate", "differs"),
        ("[#12] ", "expected"),
        ("", "expected"),
    ],
)
def test_invalid_subjects(subject: str, fragment: str) -> None:
    errors = check_subject(subject, issue="12")
    assert any(fragment in error for error in errors), errors


def test_pull_request_collects_all_violations() -> None:
    errors = check_pull_request("bad-branch", "no issue here", ["[#1] Added thing"])
    assert len(errors) >= 3


def test_pull_request_ok() -> None:
    assert (
        check_pull_request("ci/1-pr-workflow", "[#1] Add CI", ["[#1] Add script", "[#1] Fix it"])
        == []
    )


def test_pull_request_requires_commits() -> None:
    assert check_pull_request("ci/1-x", "[#1] Add CI", []) != []


def test_pull_request_mismatched_issue_in_commit() -> None:
    errors = check_pull_request("ci/1-x", "[#1] Add CI", ["[#2] Add script"])
    assert any("differs" in error for error in errors)


@pytest.mark.parametrize(
    ("branch", "actor", "exempt"),
    [
        ("dependabot/uv/pytest-9", "dependabot[bot]", True),
        ("dependabot/uv/pytest-9", "", False),
        ("dependabot/uv/pytest-9", "someone", False),
        ("ci/1-x", "dependabot[bot]", False),
        ("ci/1-x", "someone", False),
        ("dependabotx/1", "dependabot[bot]", False),
    ],
)
def test_exemption_needs_both_branch_and_bot(branch: str, actor: str, exempt: bool) -> None:
    assert is_exempt(branch, actor) is exempt


def test_exempt_pull_request_skips_checks() -> None:
    assert check_pull_request("dependabot/uv/x", "Bump x", ["Bump x"], "dependabot[bot]") == []


def test_spoofed_dependabot_branch_is_still_checked() -> None:
    assert check_pull_request("dependabot/uv/x", "whatever", ["whatever"], "someone") != []
