"""`riverbend-voice`: start the voice server and the speech worker with one command (R-161)."""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from collections.abc import Callable, Mapping, Sequence

import uvicorn

from riverbend.agent.client import ApiClient, ApiProblem
from riverbend.agent.factory import (
    anthropic_model,
    http_client,
    model_name,
    pending_ttl_minutes,
)
from riverbend.agent.orchestrator import Agent
from riverbend.agent.prompt import load_system_prompt
from riverbend.clock import SystemClock
from riverbend.config import load_env
from riverbend.voice.config import VoiceSettings
from riverbend.voice.errors import CallSetupFailed
from riverbend.voice.server import MAX_WEBSOCKET_BYTES, AgentFactory, create_voice_app
from riverbend.voice.session import CallAgent
from riverbend.voice.supervisor import WorkerProcess

HOST = "127.0.0.1"
# The worker gets only what it needs: never the API key, never the rest of the environment.
WORKER_ENV_NAMES = ("PATH", "HOME", "LANG", "TMPDIR", "RIVERBEND_VOICE_MODELS")


def worker_environment(environ: Mapping[str, str]) -> dict[str, str]:
    return {
        name: value
        for name, value in environ.items()
        if name in WORKER_ENV_NAMES or name.startswith("VOICE_")
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="riverbend-voice", description="Riverbend scheduling assistant, by voice (browser)."
    )
    parser.add_argument("--api-url", help="Base URL of a running API; default: in-process.")
    parser.add_argument("--model", help="Model id (default: RIVERBEND_MODEL or the built-in one).")
    parser.add_argument("--port", type=int, help="Port to listen on (default: VOICE_PORT or 8765).")
    return parser


def agent_factory(api_url: str | None, model: str | None, ttl: int) -> AgentFactory:
    """One agent per call, all sharing one API client transport."""
    http = http_client(api_url)

    def build() -> tuple[CallAgent, str]:
        client = ApiClient(http, f"voice-{secrets.token_urlsafe(16)}")
        try:
            agent = Agent(
                anthropic_model(model_name(model, os.environ), os.environ),
                client,
                SystemClock(),
                load_system_prompt(),
                pending_ttl_minutes=ttl,
            )
            name = client.clinic_info()["name"]
        except ApiProblem as problem:
            raise CallSetupFailed(
                f"The scheduling system is not available: {problem.message}"
            ) from problem
        return agent, f"Hello, this is the {name} scheduling assistant. How can I help?"

    return build


def main(
    argv: Sequence[str] | None = None,
    *,
    serve: Callable[..., None] = uvicorn.run,
) -> int:
    args = build_parser().parse_args(argv)
    report = load_env()
    if not report.has_credentials:
        print(report.explain())
        return 2
    try:
        settings = VoiceSettings.from_env(os.environ)
        ttl = pending_ttl_minutes(os.environ)
    except ValueError as problem:
        print(str(problem))
        return 2
    port = args.port or settings.port
    worker = WorkerProcess(
        [sys.executable, "-m", "riverbend.voice.worker"], worker_environment(os.environ)
    )
    factory = agent_factory(args.api_url, args.model, ttl)
    app = create_voice_app(
        worker,
        factory,
        silence_ms=settings.turns.silence_ms,
        max_utterance_ms=settings.turns.max_utterance_ms,
    )
    print(f"Voice assistant: open http://localhost:{port} in Chrome, Edge or Firefox.")
    serve(app, host=HOST, port=port, log_level="warning", ws_max_size=MAX_WEBSOCKET_BYTES)
    return 0


if __name__ == "__main__":
    sys.exit(main())
