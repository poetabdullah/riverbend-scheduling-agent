"""Agent-layer fixtures: the real API in memory, a controllable clock, a scripted model."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient

from riverbend.agent.client import ApiClient
from riverbend.agent.model import ModelReply, ScriptedModel
from riverbend.agent.orchestrator import Agent
from riverbend.agent.prompt import load_system_prompt
from riverbend.api.app import create_app
from riverbend.domain.config import Settings
from riverbend.storage.engine import MEMORY_URL

SEED = Path(__file__).resolve().parents[2] / "data" / "seed.json"
MONDAY_7AM = datetime.fromisoformat("2026-12-07T14:00:00+00:00")  # Monday 7 December, 07:00 local


async def no_sleep(_seconds: float) -> None:
    """The API's verification delay, skipped: tests run on a controllable clock."""


class MutableClock:
    def __init__(self, instant: datetime) -> None:
        self.instant = instant

    def now(self) -> datetime:
        return self.instant

    def advance(self, **delta: float) -> None:
        self.instant += timedelta(**delta)


@dataclass
class Rig:
    agent: Agent
    model: ScriptedModel
    clock: MutableClock
    http: httpx.Client
    client: ApiClient

    def last_tool_result(self, name: str | None = None) -> dict[str, Any]:
        """The most recent tool_result the model was given (optionally for one tool)."""
        for request in reversed(self.model.requests):
            for message in reversed(request["messages"]):
                if message["role"] == "user" and isinstance(message["content"], list):
                    for block in reversed(message["content"]):
                        if block.get("type") == "tool_result":
                            return parse_tool_output(block["content"])
        raise AssertionError("no tool result found")


def parse_tool_output(content: str) -> dict[str, Any]:
    """A tool_result's JSON, from inside its <tool_output> delimiters."""
    assert content.startswith("<tool_output>")
    assert content.endswith("</tool_output>")
    return dict(json.loads(content.removeprefix("<tool_output>").removesuffix("</tool_output>")))


def state_text(request: dict[str, Any]) -> str:
    """The <state> block the agent appended to the last message of a model request."""
    last = request["messages"][-1]
    assert last["role"] == "user"
    text = str(last["content"][-1]["text"])
    assert text.startswith("<state>")
    return text


def tool_results(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for message in messages:
        if message["role"] == "user" and isinstance(message["content"], list):
            out += [
                parse_tool_output(b["content"])
                for b in message["content"]
                if b.get("type") == "tool_result"
            ]
    return out


@pytest.fixture
def make_rig() -> Iterator[Callable[..., Rig]]:
    built: list[Any] = []

    def build(
        script: list[ModelReply | Callable[[list[dict[str, Any]]], ModelReply]],
        settings: Settings | None = None,
        session: str = "agent-session-0001",
        seed: Path = SEED,
        pending_ttl_minutes: int = 10,
    ) -> Rig:
        clock = MutableClock(MONDAY_7AM)
        app = create_app(
            db_url=MEMORY_URL,
            clock=clock,
            settings=settings or Settings(),
            seed_path=seed,
            sleep=no_sleep,
        )
        built.append(app)
        http = TestClient(app)
        client = ApiClient(http, session)
        model = ScriptedModel(list(script))
        agent = Agent(
            model, client, clock, load_system_prompt(), pending_ttl_minutes=pending_ttl_minutes
        )
        return Rig(agent, model, clock, http, client)

    yield build
    for app in built:
        app.state.engine.dispose()


def pending_id(messages: list[dict[str, Any]]) -> str:
    """The pending_id from the latest prepare result in the conversation so far."""
    for result in reversed(tool_results(messages)):
        if "pending_id" in result:
            return str(result["pending_id"])
    raise AssertionError("no pending_id in the conversation")
