"""pre-commit hook: refuse to commit binary files (they bloat history and hide changes)."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

SAMPLE_BYTES = 8192


def is_binary(data: bytes) -> bool:
    """A NUL byte in the first chunk is the standard cheap signal for binary content."""
    return b"\x00" in data[:SAMPLE_BYTES]


def binary_files(paths: Sequence[str]) -> list[str]:
    found: list[str] = []
    for name in paths:
        path = Path(name)
        if path.is_file() and is_binary(path.read_bytes()[:SAMPLE_BYTES]):
            found.append(name)
    return found


def main(argv: Sequence[str]) -> int:
    found = binary_files(argv[1:])
    for name in found:
        print(f"::error::{name} looks binary; do not commit binary files", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
