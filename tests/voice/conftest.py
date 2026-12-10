"""Voice test rig: a fake worker subprocess that speaks the real protocol, and a fake browser."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Any

from riverbend.voice import protocol as p
from riverbend.voice.supervisor import WorkerProcess

FAKE_WORKER = Path(__file__).parent / "fake_worker.py"


class SpyWorker(WorkerProcess):
    """A worker that remembers what was sent to it, so a test can see what was not."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.sent: list[tuple[p.Message, bytes]] = []

    async def send(self, message: p.Message, payload: bytes = b"") -> None:
        self.sent.append((message, payload))
        await super().send(message, payload)

    def microphone_chunks(self) -> int:
        return sum(isinstance(message, p.Audio) for message, _ in self.sent)

    def kill_process(self) -> None:
        """Kill the worker process from outside, as a crash would."""
        assert self._process is not None
        self._process.kill()


def fake_worker(
    mode: str = "ok",
    stt: list[str] | None = None,
    *,
    startup_timeout: float = 20.0,
    stop_grace: float = 5.0,
    word_ms: int = 10,
    state: Path | None = None,
    crashes: int = 1,
) -> SpyWorker:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "FAKE_MODE": mode,
        "FAKE_STT": json.dumps(stt or []),
        "FAKE_WORD_MS": str(word_ms),
        "FAKE_CRASHES": str(crashes),
    }
    if state is not None:
        env["FAKE_STATE"] = str(state)
    return SpyWorker(
        [sys.executable, str(FAKE_WORKER)],
        env,
        startup_timeout=startup_timeout,
        stop_grace=stop_grace,
    )


class FakeBrowser:
    """Records what the server sends; `wait_for` waits for a message that matches."""

    def __init__(self) -> None:
        self.messages: list[dict[str, Any]] = []
        self.audio: list[bytes] = []
        self._changed = asyncio.Event()

    async def send_json(self, payload: dict[str, Any]) -> None:
        self.messages.append(payload)
        self._wake()

    async def send_audio(self, pcm: bytes) -> None:
        self.audio.append(pcm)
        self._wake()

    def _wake(self) -> None:
        self._changed.set()

    def of_type(self, kind: str) -> list[dict[str, Any]]:
        return [m for m in self.messages if m["type"] == kind]

    async def wait_for(self, kind: str, *, count: int = 1, timeout: float = 15.0) -> dict[str, Any]:
        async def until() -> dict[str, Any]:
            while len(self.of_type(kind)) < count:
                self._changed.clear()
                await self._changed.wait()
            return self.of_type(kind)[count - 1]

        try:
            return await asyncio.wait_for(until(), timeout)
        except TimeoutError:
            seen = [(m["type"], m.get("reason") or m.get("text")) for m in self.messages]
            raise AssertionError(
                f"no {kind} #{count} in {timeout}s; the page was sent {seen}"
            ) from None


def run[T](scenario: Callable[[], Coroutine[Any, Any, T]]) -> T:
    """Run one async scenario to completion on a fresh event loop."""
    return asyncio.run(scenario())


async def eventually(condition: Callable[[], bool], timeout: float = 10.0) -> None:
    """Wait until `condition()` holds; a failure names the timeout, not a vague assertion."""

    async def poll() -> None:
        while not condition():
            await asyncio.sleep(0.01)

    await asyncio.wait_for(poll(), timeout)
