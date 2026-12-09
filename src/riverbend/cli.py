"""Text interface: read a line, print the agent's reply. All logic lives in the agent core."""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from collections.abc import Callable, Sequence

import httpx2 as httpx

from riverbend.agent.client import ApiClient, ApiProblem
from riverbend.agent.factory import (
    anthropic_model,
    http_client,
    model_name,
    pending_ttl_minutes,
)
from riverbend.agent.model import DEFAULT_MODEL, Model
from riverbend.agent.orchestrator import Agent
from riverbend.agent.prompt import load_system_prompt
from riverbend.clock import Clock, SystemClock
from riverbend.config import load_env

EXIT_WORDS = {"quit", "exit", "bye", "goodbye"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="riverbend", description="Riverbend General Hospital scheduling assistant (text)."
    )
    parser.add_argument(
        "--api-url",
        help="Base URL of a running API (make run-api); by default the API runs in-process.",
    )
    parser.add_argument("--model", help=f"Model id (default: RIVERBEND_MODEL or {DEFAULT_MODEL}).")
    return parser


def _anthropic_model(name: str | None) -> Model:
    return anthropic_model(model_name(name, os.environ), os.environ)


def main(
    argv: Sequence[str] | None = None,
    *,
    read: Callable[[str], str] = input,
    write: Callable[[str], None] = print,
    http: httpx.Client | None = None,
    model: Model | None = None,
    clock: Clock | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    report = load_env()
    if model is None and not report.has_credentials:
        write(report.explain())
        return 2
    try:
        ttl = pending_ttl_minutes(os.environ)
    except ValueError as problem:
        write(str(problem))
        return 2
    client = ApiClient(http or http_client(args.api_url), f"cli-{secrets.token_urlsafe(16)}")
    try:
        agent = Agent(
            model or _anthropic_model(args.model),
            client,
            clock or SystemClock(),
            load_system_prompt(),
            pending_ttl_minutes=ttl,
        )
        name = client.clinic_info()["name"]
        write(f"Hello, this is the {name} scheduling assistant. How can I help?")
    except ApiProblem as problem:
        write(f"The scheduling system is not available: {problem.message}")
        return 1
    try:
        while True:
            try:
                line = read("> ").strip()
            except EOFError:
                break
            if line.casefold() in EXIT_WORDS:
                break
            if line:
                write(agent.handle(line))
    finally:
        agent.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
