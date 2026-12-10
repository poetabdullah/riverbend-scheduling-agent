"""The voice server when a call fails: a closed tab, and an agent that cannot be built (A-51;
R-187, R-231; rows CL-11, CL-14). Real server over the test client, fake worker."""

from __future__ import annotations

import json
from typing import Any, cast

from fastapi import WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketState

from riverbend.voice.failures import SETUP_FAILED
from riverbend.voice.server import _run_call, create_voice_app
from riverbend.voice.session import CallAgent
from tests.voice.conftest import eventually, fake_worker, run
from tests.voice.stubs import StubAgent
from tests.voice.test_server import BASE, ORIGIN, read_until


class DroppedSocket:
    """A socket whose browser vanishes (a closed tab, a dead network) once the greeting is sent.
    The test client cannot show this: it cancels the server's task when its own block ends."""

    client_state = WebSocketState.CONNECTED

    def __init__(self) -> None:
        self.texts: list[dict[str, Any]] = []
        self.closed = False

    async def send_text(self, text: str) -> None:
        self.texts.append(json.loads(text))

    async def send_bytes(self, pcm: bytes) -> None:
        del pcm

    async def receive(self) -> dict[str, Any]:
        await eventually(lambda: any(m["type"] == "reply_done" for m in self.texts))
        return {"type": "websocket.disconnect", "code": 1006}

    async def close(self, code: int = 1000) -> None:
        del code
        self.closed = True


def test_a_browser_that_disconnects_ends_the_call_and_closes_the_agent() -> None:
    agent = StubAgent()
    socket = DroppedSocket()

    async def go() -> None:
        worker = fake_worker("ok", [])
        await worker.start()
        try:
            await _run_call(cast(WebSocket, socket), worker, lambda: (agent, "Hello."), 200, 30_000)
        finally:
            await worker.stop()

    run(go)
    assert agent.closed  # the call ended itself: nobody pressed hang up
    assert socket.closed


def test_an_agent_that_cannot_be_built_for_any_reason_says_so_without_the_reason() -> None:
    def factory() -> tuple[CallAgent, str]:
        raise KeyError("/Users/someone/prompt.md")

    app = create_voice_app(fake_worker(), factory, silence_ms=200, max_utterance_ms=30_000)
    with (
        TestClient(app, base_url=BASE) as client,
        client.websocket_connect("/ws", headers=ORIGIN) as socket,
    ):
        error = read_until(socket, "error")
        assert (error["code"], error["message"]) == ("call_setup_failed", SETUP_FAILED)
        assert socket.receive()["type"] == "websocket.close"
