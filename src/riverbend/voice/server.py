"""The voice server: one page, one WebSocket, one call at a time (R-164, R-202).

Binds to 127.0.0.1 and refuses a WebSocket whose Origin is not this server's own host. The worker
starts with the server (model loading takes several seconds) and is shared by successive calls.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from starlette.websockets import WebSocketState

from riverbend.voice.errors import CallSetupFailed, VoiceError, WorkerUnavailable
from riverbend.voice.failures import SETUP_FAILED
from riverbend.voice.session import CallAgent, VoiceSession
from riverbend.voice.supervisor import WorkerProcess

WEB = Path(__file__).parent / "web"
MAX_CONTROL_CHARS = 4096
MAX_WEBSOCKET_BYTES = 256 * 1024  # uvicorn drops a connection that sends a bigger message
LOCAL_HOSTNAMES = {"127.0.0.1", "localhost", "::1"}
logger = logging.getLogger(__name__)
# Everything the page loads comes from this server; the socket is to this server too.
CONTENT_SECURITY_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; "
    "connect-src 'self'; media-src 'self'; base-uri 'none'; form-action 'none'"
)
AgentFactory = Callable[[], tuple[CallAgent, str]]  # the agent and its greeting; may block


class _SocketBrowser:
    """The browser end of a call. Messages for a client that has gone are dropped."""

    def __init__(self, socket: WebSocket) -> None:
        self._socket = socket

    async def send_json(self, payload: dict[str, Any]) -> None:
        if self._socket.client_state is WebSocketState.CONNECTED:
            await self._socket.send_text(json.dumps(payload))

    async def send_audio(self, pcm: bytes) -> None:
        if self._socket.client_state is WebSocketState.CONNECTED:
            await self._socket.send_bytes(pcm)


class CallEnded(Exception):
    """The session ended itself (a failure it reported to the caller); close the socket."""


def origin_allowed(origin: str | None, host: str | None) -> bool:
    """A browser page on this server sends its own host as Origin; anything else is refused."""
    if not origin or not host:
        return False
    parts = urlsplit(origin)
    return parts.netloc == host and (parts.hostname or "") in LOCAL_HOSTNAMES


def create_voice_app(
    worker: WorkerProcess,
    agent_factory: AgentFactory,
    *,
    silence_ms: int,
    max_utterance_ms: int,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            await worker.start()
        except WorkerUnavailable as problem:
            logger.error("%s", problem.message)
            raise
        try:
            yield
        finally:
            await worker.stop()

    app = FastAPI(title="Riverbend voice", lifespan=lifespan, docs_url=None, redoc_url=None)
    one_call = asyncio.Lock()

    _add_page_routes(app)

    @app.websocket("/ws")
    async def call(socket: WebSocket) -> None:
        if not origin_allowed(socket.headers.get("origin"), socket.headers.get("host")):
            await socket.close(code=1008)
            return
        await socket.accept()
        if one_call.locked():
            await socket.send_text(
                json.dumps(
                    {"type": "error", "code": "busy", "message": "Another call is in progress."}
                )
            )
            await socket.close()
            return
        async with one_call:
            await _run_call(socket, worker, agent_factory, silence_ms, max_utterance_ms)

    return app


def _add_page_routes(app: FastAPI) -> None:
    def asset(name: str, media_type: str) -> Response:
        headers = {"Content-Security-Policy": CONTENT_SECURITY_POLICY, "Cache-Control": "no-store"}
        return FileResponse(WEB / name, media_type=media_type, headers=headers)

    def handler(name: str, media_type: str) -> Callable[[], Awaitable[Response]]:
        async def serve() -> Response:
            return asset(name, media_type)

        return serve

    for path, name, media_type in (
        ("/", "index.html", "text/html"),
        ("/app.css", "app.css", "text/css"),
        ("/app.js", "app.js", "text/javascript"),
        ("/playback.js", "playback.js", "text/javascript"),
        ("/failures.js", "failures.js", "text/javascript"),
        ("/capture-worklet.js", "capture-worklet.js", "text/javascript"),
    ):
        app.add_api_route(path, handler(name, media_type), methods=["GET"])


async def _run_call(
    socket: WebSocket,
    worker: WorkerProcess,
    agent_factory: AgentFactory,
    silence_ms: int,
    max_utterance_ms: int,
) -> None:
    browser = _SocketBrowser(socket)
    try:
        agent, greeting = await asyncio.to_thread(agent_factory)
    except VoiceError as problem:
        await browser.send_json({"type": "error", "code": problem.code, "message": problem.message})
        await _close(socket)
        return
    except Exception as problem:  # noqa: BLE001 - told to the caller by type only, never its text
        logger.error("the agent could not be built: %s", type(problem).__name__)
        await browser.send_json(
            {"type": "error", "code": CallSetupFailed.code, "message": SETUP_FAILED}
        )
        await _close(socket)
        return
    session = VoiceSession(
        worker,
        browser,
        agent,
        greeting,
        silence_ms=silence_ms,
        clock=time.perf_counter,
        max_utterance_ms=max_utterance_ms,
    )
    try:
        await session.start()
        async with asyncio.TaskGroup() as group:
            group.create_task(session.pump())
            group.create_task(_receive(socket, session))
            group.create_task(_until_ended(session))
    except* WorkerUnavailable as problem:
        await session.end(problem.exceptions[0].args[0])
    except* WebSocketDisconnect, CallEnded:
        pass
    finally:
        await session.end()
        await _close(socket)


async def _until_ended(session: VoiceSession) -> None:
    await session.ended.wait()
    raise CallEnded


async def _receive(socket: WebSocket, session: VoiceSession) -> None:
    while True:
        message = await socket.receive()
        if message["type"] == "websocket.disconnect":
            raise WebSocketDisconnect(message.get("code", 1000))
        if message.get("bytes") is not None:
            await session.on_microphone(message["bytes"])
        elif message.get("text") is not None:
            control = _parse_control(message["text"])
            if control is None:
                continue
            if control.get("type") == "hangup":
                raise WebSocketDisconnect(1000)
            await session.on_control(control)


def _parse_control(text: str) -> dict[str, Any] | None:
    """A control message from the page, or None for anything that is not a small JSON object."""
    if len(text) > MAX_CONTROL_CHARS:
        return None
    try:
        control = json.loads(text)
    except ValueError, RecursionError:
        return None
    return control if isinstance(control, dict) else None


async def _close(socket: WebSocket) -> None:
    with contextlib.suppress(RuntimeError):  # already closed by the other side
        await socket.close()
