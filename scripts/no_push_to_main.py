"""pre-push hook: refuse any push whose remote ref is refs/heads/main.

Git feeds one line per ref on stdin: "<local ref> <local sha> <remote ref> <remote sha>".
This is an accident guard; the CI checks on the PR are the real gate while the repo is private.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterable

PROTECTED_REF = "refs/heads/main"


def refused_refs(lines: Iterable[str]) -> list[str]:
    """Return the protected remote refs that the push would update."""
    refused: list[str] = []
    for line in lines:
        parts = line.split()
        if len(parts) == 4 and parts[2] == PROTECTED_REF:
            refused.append(parts[2])
    return refused


def main() -> int:
    """Use PRE_COMMIT_REMOTE_BRANCH under the pre-commit framework, else read refs from stdin."""
    pre_commit_ref = os.environ.get("PRE_COMMIT_REMOTE_BRANCH")
    if pre_commit_ref is not None:
        blocked = pre_commit_ref == PROTECTED_REF
    else:
        blocked = not sys.stdin.isatty() and bool(refused_refs(sys.stdin))
    if blocked:
        print("Refusing to push to main. Push a branch and open a PR.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
