"""Voice test rig: a fake worker subprocess that speaks the real protocol, and a fake browser."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Any

from riverbend.voice.supervisor import WorkerProcess

FAKE_WORKER = Path(__file__).parent / "fake_worker.py"


def fake_worker(
    mode: str = "ok",
    stt: list[str] | None = None,
    *,
    startup_timeout: float = 20.0,
    stop_grace: float = 5.0,
) -> WorkerProcess:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "FAKE_MODE": mode,
        "FAKE_STT": json.dumps(stt or []),
    }
    return WorkerProcess(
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

        return await asyncio.wait_for(until(), timeout)


def run[T](scenario: Callable[[], Coroutine[Any, Any, T]]) -> T:
    """Run one async scenario to completion on a fresh event loop."""
    return asyncio.run(scenario())
