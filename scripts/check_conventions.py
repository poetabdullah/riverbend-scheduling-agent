"""Validate branch names, PR titles and commit subjects against the repo conventions.

Formats (see CLAUDE.md); NNN is a 3-digit work number:
  branch   <type>/<NNN>-<slug>   type in feature|fix|chore|docs|ci, slug kebab-case <= 40 chars
  subject  [NNN] <Imperative>    <= 72 characters; used for the PR title and every commit

CI validates the branch and PR title (the squash commit takes the PR title). The commit-msg
hook validates each local commit subject and, on a conforming branch, its number.
Dependabot PRs (dependabot/ branch and bot author) are exempt.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

TYPES = ("feature", "fix", "chore", "docs", "ci")
MAX_SLUG = 40
MAX_SUBJECT = 72

BRANCH_RE = re.compile(
    rf"^(?P<type>{'|'.join(TYPES)})/(?P<num>[0-9]{{3}})-(?P<slug>[a-z0-9]+(?:-[a-z0-9]+)*)$"
)
SUBJECT_RE = re.compile(r"^\[(?P<num>[0-9]{3})\] (?P<summary>\S.*)$")

DEPENDABOT_PREFIX = "dependabot/"
DEPENDABOT_ACTOR = "dependabot[bot]"

# Words ending in -ed / -ing that are still imperative verbs.
_IMPERATIVE_EXCEPTIONS = frozenset(
    {"embed", "speed", "seed", "feed", "need", "proceed", "succeed", "exceed", "bleed", "bring"}
)


def is_exempt(branch: str, actor: str = "") -> bool:
    """Exempt only PRs that are both on a dependabot/ branch and opened by the Dependabot bot."""
    return branch.startswith(DEPENDABOT_PREFIX) and actor == DEPENDABOT_ACTOR


def check_branch(branch: str) -> list[str]:
    match = BRANCH_RE.match(branch)
    if match is None:
        return [
            f"branch {branch!r}: expected <type>/<NNN>-<slug> with type in "
            f"{'|'.join(TYPES)}, a 3-digit number and a kebab-case slug"
        ]
    if len(match["slug"]) > MAX_SLUG:
        return [f"branch {branch!r}: slug is {len(match['slug'])} chars, max {MAX_SLUG}"]
    return []


def branch_number(branch: str) -> str | None:
    match = BRANCH_RE.match(branch)
    return match["num"] if match else None


def check_subject(subject: str, number: str | None = None, label: str = "subject") -> list[str]:
    """Check one commit subject or PR title. If ``number`` is given it must match."""
    errors: list[str] = []
    if len(subject) > MAX_SUBJECT:
        errors.append(f"{label} {subject!r}: {len(subject)} chars, max {MAX_SUBJECT}")
    match = SUBJECT_RE.match(subject)
    if match is None:
        errors.append(f"{label} {subject!r}: expected '[NNN] <Imperative summary>'")
        return errors
    if number is not None and match["num"] != number:
        errors.append(f"{label} {subject!r}: number [{match['num']}] differs from branch {number}")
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


def check_pull_request(branch: str, title: str, actor: str = "") -> list[str]:
    """Return every violation for a PR (branch name and title); empty means it conforms."""
    if is_exempt(branch, actor):
        return []
    return check_branch(branch) + check_subject(title, branch_number(branch), label="PR title")


def commit_message_subject(message: str) -> str:
    """First non-comment, non-blank line of a commit message file."""
    for line in message.splitlines():
        if line.strip() and not line.startswith("#"):
            return line.rstrip()
    return ""


def current_branch() -> str:
    return subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


_WORKING_HISTORY_PREFIXES = ("Merge ", "fixup! ", "squash! ")


def check_commit_message(message: str, branch: str) -> list[str]:
    """Commit-msg hook: subject format, plus the branch's number when the branch conforms.

    Merge, fixup! and squash! commits are working history that the squash merge discards.
    """
    subject = commit_message_subject(message)
    if subject.startswith(_WORKING_HISTORY_PREFIXES):
        return []
    return check_subject(subject, branch_number(branch), label="commit")


def _report(errors: list[str]) -> int:
    for error in errors:
        print(f"::error::{error}", file=sys.stderr)
    return 1 if errors else 0


def main(argv: list[str]) -> int:
    """`commit-msg FILE` and `branch` (local hooks) or the env-driven PR check (CI)."""
    if len(argv) == 2 and argv[1] == "branch":
        return _report(check_branch(current_branch()))
    if len(argv) == 3 and argv[1] == "commit-msg":
        with open(argv[2], encoding="utf-8") as handle:
            message = handle.read()
        return _report(check_commit_message(message, current_branch()))
    branch = os.environ["PR_BRANCH"]
    title = os.environ["PR_TITLE"]
    actor = os.environ.get("PR_ACTOR", "")
    status = _report(check_pull_request(branch, title, actor))
    if status == 0:
        print("conventions ok" + (" (exempt)" if is_exempt(branch, actor) else ""))
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv))
