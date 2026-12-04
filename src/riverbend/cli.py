"""Text interface entrypoint. Stub proving packaging and the entrypoint are wired."""

from __future__ import annotations

import argparse
from collections.abc import Sequence


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="riverbend", description="Riverbend General Hospital scheduling assistant (text)."
    )
    parser.add_argument(
        "--api-url",
        help="Base URL of a running API; by default the API runs in-process.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    build_parser().parse_args(argv)
    print("The chat agent is not built yet.")
    return 0
