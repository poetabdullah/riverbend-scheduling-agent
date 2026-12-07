"""Text interface: read a line, print the agent's reply. All logic lives in the agent core."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from uuid import uuid4

import anthropic
import httpx2 as httpx
from dotenv import load_dotenv

from riverbend.agent.client import ApiClient, ApiProblem
from riverbend.agent.model import DEFAULT_MODEL, AnthropicModel, Model
from riverbend.agent.orchestrator import Agent
from riverbend.agent.prompt import load_system_prompt
from riverbend.clock import Clock, SystemClock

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


def _http_client(api_url: str | None) -> httpx.Client:
    if api_url:
        return httpx.Client(base_url=api_url, timeout=30)
    from fastapi.testclient import TestClient  # in-process transport: an httpx.Client, no server

    from riverbend.api.app import create_app

    return TestClient(create_app())


def model_name(argument: str | None, environ: Mapping[str, str]) -> str:
    """--model beats RIVERBEND_MODEL, which beats the default (R-136)."""
    return argument or environ.get("RIVERBEND_MODEL") or DEFAULT_MODEL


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
    load_dotenv()  # the only place a .env file is read
    if model is None and not (
        os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
    ):
        write("No model credentials found. Set ANTHROPIC_API_KEY in .env (see .env.example).")
        return 2
    client = ApiClient(http or _http_client(args.api_url), f"cli-{uuid4().hex[:16]}")
    try:
        agent = Agent(
            model or _anthropic_model(args.model),
            client,
            clock or SystemClock(),
            load_system_prompt(),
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
