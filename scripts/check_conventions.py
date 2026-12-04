"""Validate branch name, PR title and commit subjects against the repo's PR conventions.

Formats (see CLAUDE.md):
  branch   <type>/<issue>-<slug>      type in feature|fix|chore|docs|ci, slug kebab-case <= 40 chars
  subject  [#<issue>] <Imperative>    <= 72 characters; the same issue number as the branch

Dependabot PRs (dependabot/ branch and bot author) are exempt; they cannot carry an issue number.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Sequence

TYPES = ("feature", "fix", "chore", "docs", "ci")
MAX_SLUG = 40
MAX_SUBJECT = 72

BRANCH_RE = re.compile(
    rf"^(?P<type>{'|'.join(TYPES)})/(?P<issue>\d+)-(?P<slug>[a-z0-9]+(?:-[a-z0-9]+)*)$"
)
SUBJECT_RE = re.compile(r"^\[#(?P<issue>\d+)\] (?P<summary>\S.*)$")

DEPENDABOT_PREFIX = "dependabot/"
DEPENDABOT_ACTOR = "dependabot[bot]"

# Words ending in -ed / -ing that are still imperative verbs.
_IMPERATIVE_EXCEPTIONS = frozenset(
    {
        "embed",
        "speed",
        "seed",
        "feed",
        "need",
        "proceed",
        "succeed",
        "exceed",
        "bleed",
        "bring",
        "string",
    }
)


def is_exempt(branch: str, actor: str = "") -> bool:
    """Exempt only PRs that are both on a dependabot/ branch and opened by the Dependabot bot."""
    return branch.startswith(DEPENDABOT_PREFIX) and actor == DEPENDABOT_ACTOR


def check_branch(branch: str) -> list[str]:
    match = BRANCH_RE.match(branch)
    if match is None:
        return [
            f"branch {branch!r}: expected <type>/<issue>-<slug> with type in "
            f"{'|'.join(TYPES)} and a kebab-case slug"
        ]
    if len(match["slug"]) > MAX_SLUG:
        return [f"branch {branch!r}: slug is {len(match['slug'])} chars, max {MAX_SLUG}"]
    return []


def branch_issue(branch: str) -> str | None:
    match = BRANCH_RE.match(branch)
    return match["issue"] if match else None


def check_subject(subject: str, issue: str | None = None, label: str = "subject") -> list[str]:
    """Check one commit subject or PR title. If ``issue`` is given it must match."""
    errors: list[str] = []
    if len(subject) > MAX_SUBJECT:
        errors.append(f"{label} {subject!r}: {len(subject)} chars, max {MAX_SUBJECT}")
    match = SUBJECT_RE.match(subject)
    if match is None:
        errors.append(f"{label} {subject!r}: expected '[#<issue>] <Imperative summary>'")
        return errors
    if issue is not None and match["issue"] != issue:
        errors.append(
            f"{label} {subject!r}: issue #{match['issue']} differs from branch issue #{issue}"
        )
    summary = match["summary"]
    first = summary.split()[0]
    if not first[0].isupper():
        errors.append(f"{label} {subject!r}: summary must start with a capital letter")
    word = first.lower().rstrip(".,:;")
    if word not in _IMPERATIVE_EXCEPTIONS and word.endswith(("ed", "ing")):
        errors.append(f"{label} {subject!r}: use the imperative mood ('Add', not 'Added'/'Adding')")
    if summary.endswith("."):
        errors.append(f"{label} {subject!r}: no trailing period")
    return errors


def check_pull_request(
    branch: str, title: str, subjects: Sequence[str], actor: str = ""
) -> list[str]:
    """Return every violation for a PR; an empty list means it conforms."""
    if is_exempt(branch, actor):
        return []
    errors = check_branch(branch)
    issue = branch_issue(branch)
    errors += check_subject(title, issue, label="PR title")
    for subject in subjects:
        errors += check_subject(subject, issue, label="commit")
    if not subjects:
        errors.append("no commits found in the PR range")
    return errors


def commit_subjects(base: str, head: str) -> list[str]:
    out = subprocess.run(
        ["git", "log", "--no-merges", "--reverse", "--format=%s", f"{base}..{head}"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [line for line in out.splitlines() if line]


def main() -> int:
    """Read PR facts from the environment (safe against shell injection in titles)."""
    branch = os.environ["PR_BRANCH"]
    title = os.environ["PR_TITLE"]
    actor = os.environ.get("PR_ACTOR", "")
    subjects = (
        []
        if is_exempt(branch, actor)
        else commit_subjects(os.environ["BASE_SHA"], os.environ["HEAD_SHA"])
    )
    errors = check_pull_request(branch, title, subjects, actor)
    for error in errors:
        print(f"::error::{error}")
    if errors:
        return 1
    print("conventions ok" + (" (exempt)" if is_exempt(branch, actor) else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
