"""Live smoke: one scripted booking conversation against the real model (manual, costs money).

Run with `make smoke-live`. It reads the key from `.env` the way the CLI does and never prints it.
Reports, for each model call, input, output, cache-read and cache-write tokens and latency, so
the caching behaviour recorded in A-20 can be checked against measurements. Never run in CI.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from fastapi.testclient import TestClient

from riverbend.agent.client import ApiClient
from riverbend.agent.model import AnthropicModel
from riverbend.agent.orchestrator import Agent
from riverbend.agent.prompt import load_system_prompt
from riverbend.api.app import create_app
from riverbend.cli import model_name
from riverbend.clock import SystemClock
from riverbend.storage.engine import file_url

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "test-results" / "live" / "smoke.txt"
CONVERSATION = (
    "Hi, I'd like to book a follow-up visit sometime next week in the afternoon.",
    "The first one works. It's for me: Jordan Smith, born 4 March 1985.",
    "Yes, that's right.",
)
PATIENT = {"name": "Jordan Smith", "date_of_birth": "1985-03-04"}


def main() -> int:
    lines: list[str] = []

    def show(text: str) -> None:
        show(text)
        lines.append(text)

    load_dotenv(ROOT / ".env")
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        show("No model credentials: set ANTHROPIC_API_KEY in .env (see .env.example).")
        return 2
    model_id = model_name(None, os.environ)
    app = create_app(
        db_url=file_url(Path(tempfile.mkdtemp()) / "smoke.db"),
        clock=SystemClock(),
        seed_path=ROOT / "data" / "seed.json",
    )
    http = TestClient(app)
    agent = Agent(
        AnthropicModel(anthropic.Anthropic(), model_id),
        ApiClient(http, "live-smoke-session"),
        SystemClock(),
        load_system_prompt(),
    )
    show(f"model id: {model_id}")
    for number, line in enumerate(CONVERSATION, start=1):
        first_call = len(agent.stats)
        reply = agent.handle(line)
        show(f"\nturn {number}\n  patient: {line}\n  agent:   {reply}")
        for index, stat in enumerate(agent.stats[first_call:], start=1):
            usage = stat.usage
            show(
                f"  call {index}: input={usage.input_tokens} output={usage.output_tokens} "
                f"cache_read={usage.cache_read_tokens} cache_write={usage.cache_write_tokens} "
                f"latency={stat.seconds:.2f}s"
            )
    agent.close()
    found = http.post(
        "/appointment-lookup", json=PATIENT, headers={"X-Session-Id": "smoke-verify-0001"}
    )
    stored = found.json().get("appointments", []) if found.status_code == 200 else []
    calls = agent.stats
    cache_read = sum(s.usage.cache_read_tokens for s in calls)
    prompt_tokens = sum(
        s.usage.input_tokens + s.usage.cache_read_tokens + s.usage.cache_write_tokens for s in calls
    )
    show(f"\nevents: {agent.events.names()}")
    show(
        f"stored appointments: {[(a['type_name'], a['description'], a['status']) for a in stored]}"
    )
    show(
        f"totals over {len(calls)} calls: output={sum(s.usage.output_tokens for s in calls)} "
        f"cache_read={cache_read} of {prompt_tokens} prompt tokens "
        f"({100 * cache_read / max(prompt_tokens, 1):.0f}%) "
        f"latency={sum(s.seconds for s in calls):.2f}s"
    )
    app.state.engine.dispose()
    booked = bool(stored) and "flow_completed" in agent.events.names()
    show(f"RESULT: {'success' if booked else 'FAILURE (no completed booking)'}")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0 if booked else 1


if __name__ == "__main__":
    sys.exit(main())
