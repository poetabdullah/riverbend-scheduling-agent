"""A stand-in for the agent core that records what the voice layer asks of it."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

from riverbend.agent.orchestrator import Checkpoint
from riverbend.agent.state import ConversationState, Pending

NOW = datetime(2026, 12, 7, 14, 0, tzinfo=UTC)
READ_BACK = "Book a Follow-up Visit on Wednesday at one o'clock. Shall I go ahead?"


def make_pending(read_back: str = READ_BACK, action: str = "booking") -> Pending:
    return Pending(
        action=action,
        method="POST",
        path="/appointments",
        body=None,
        payload_hash="0" * 16,
        read_back=read_back,
        prepared_turn=1,
        prepared_at=NOW,
        expires_at=NOW + timedelta(minutes=10),
        idempotency_key="key-1",
    )


class StubAgent:
    """Answers with a fixed reply (or a function of what was said) and notes every hook used."""

    def __init__(self, reply: str | Callable[[str], str] = "Booked. Anything else?") -> None:
        self.reply = reply
        self.heard: list[str] = []
        self.closed = False
        self.pending: Pending | None = None
        self.commits = 0
        self.safety = False
        self.interrupted = 0
        self.restated: list[Pending] = []
        self.rollbacks = 0
        self.trimmed: list[str] = []
        self.events: list[str] = []

    @property
    def has_pending(self) -> bool:
        return self.pending is not None

    @property
    def commits_made(self) -> int:
        return self.commits

    @property
    def last_reply_was_safety(self) -> bool:
        return self.safety

    def handle(self, text: str) -> str:
        self.heard.append(text)
        return self.reply(text) if callable(self.reply) else self.reply

    def close(self) -> None:
        self.closed = True

    def interrupt(self) -> Pending | None:
        self.interrupted += 1
        dropped, self.pending = self.pending, None
        return dropped

    def restate(self, pending: Pending) -> None:
        self.restated.append(pending)
        self.pending = pending

    def checkpoint(self) -> Checkpoint:
        return Checkpoint(ConversationState("stub-session-0001", date(2026, 12, 7)), [])

    def rollback(self, checkpoint: Checkpoint) -> None:
        self.rollbacks += 1

    def trim_last_reply(self, heard: str) -> None:
        self.trimmed.append(heard)

    def note(self, event: str, **fields: Any) -> None:
        self.events.append(event)


class FakeSleep:
    """The session's `sleep`: it waits until the test fires it, so no test waits in real time."""

    def __init__(self) -> None:
        self.requested: list[tuple[float, asyncio.Future[None]]] = []

    async def __call__(self, seconds: float) -> None:
        future: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self.requested.append((seconds, future))
        await future

    @property
    def waiting(self) -> list[float]:
        """The delays still being waited for (a cancelled wait is no longer waiting)."""
        return [seconds for seconds, future in self.requested if not future.done()]

    def fire(self) -> None:
        """Let the oldest wait that is still pending finish, as if its time had come."""
        for _seconds, future in self.requested:
            if not future.done():
                future.set_result(None)
                return
        raise AssertionError("nothing is waiting")

    async def until_waiting(self, *delays: float) -> None:
        """Yield to the loop until exactly these delays are being waited for."""
        for _ in range(2000):
            if self.waiting == list(delays):
                return
            await asyncio.sleep(0)
        raise AssertionError(f"waiting for {self.waiting}, expected {list(delays)}")
