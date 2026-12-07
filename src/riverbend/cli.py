"""Text interface: read a line, print the agent's reply. All logic lives in the agent core."""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from collections.abc import Callable, Mapping, Sequence

import anthropic
import httpx2 as httpx

from riverbend.agent.client import ApiClient, ApiProblem
from riverbend.agent.model import DEFAULT_MODEL, AnthropicModel, Model
from riverbend.agent.orchestrator import Agent
from riverbend.agent.prompt import load_system_prompt
from riverbend.agent.state import DEFAULT_PENDING_TTL_MINUTES
from riverbend.clock import Clock, SystemClock
from riverbend.config import load_env

EXIT_WORDS = {"quit", "exit", "bye", "goodbye"}
# The API may hold a slowed verification for up to 30 seconds (A-28); the client must wait longer,
# or a slowed patient would be told the system is unreachable.
API_TIMEOUT_SECONDS = 60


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


def _http_client(api_url: str | None) -> httpx.Client:
    if api_url:
        return httpx.Client(base_url=api_url, timeout=API_TIMEOUT_SECONDS)
    from fastapi.testclient import TestClient  # in-process transport: an httpx.Client, no server

    from riverbend.api.app import create_app

    # An unexpected server error becomes a JSON 500 the agent can read, not a crash of the chat.
    return TestClient(create_app(), raise_server_exceptions=False)


def model_name(argument: str | None, environ: Mapping[str, str]) -> str:
    """--model beats RIVERBEND_MODEL, which beats the default (R-136)."""
    return argument or environ.get("RIVERBEND_MODEL") or DEFAULT_MODEL


def pending_ttl_minutes(environ: Mapping[str, str]) -> int:
    """How long a prepared change waits for the patient's yes (PENDING_TTL_MINUTES, R-31)."""
    raw = environ.get("PENDING_TTL_MINUTES", "").strip()
    if not raw:
        return DEFAULT_PENDING_TTL_MINUTES
    if not raw.isdigit() or int(raw) < 1:
        raise ValueError("PENDING_TTL_MINUTES must be a whole number of minutes, at least 1")
    return int(raw)


def _anthropic_model(name: str | None) -> Model:
    return AnthropicModel(anthropic.Anthropic(), model_name(name, os.environ))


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
    client = ApiClient(http or _http_client(args.api_url), f"cli-{secrets.token_urlsafe(16)}")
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
