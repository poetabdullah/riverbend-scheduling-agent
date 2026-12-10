"""The voice server: the page, the origin check and a whole call over a WebSocket (R-164, R-202)."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketTestSession
from starlette.websockets import WebSocketDisconnect

from riverbend.voice.errors import CallSetupFailed
from riverbend.voice.lifecycle import WORKER_GAVE_UP
from riverbend.voice.server import create_voice_app, origin_allowed
from riverbend.voice.session import CallAgent
from tests.voice.conftest import fake_worker
from tests.voice.fakes import silence_frame, speech_frame
from tests.voice.stubs import StubAgent

BASE = "http://localhost:8765"
# The test client always sends `Host: testserver`; a browser sends the host it connected to.
ORIGIN = {"origin": BASE, "host": "localhost:8765"}


def build_agent() -> tuple[CallAgent, str]:
    return StubAgent(), "Hello there."


def build(mode: str = "ok", stt: list[str] | None = None) -> TestClient:
    def factory() -> tuple[CallAgent, str]:
        return StubAgent(), "Hello there."

    app = create_voice_app(fake_worker(mode, stt), factory, silence_ms=200, max_utterance_ms=30_000)
    return TestClient(app, base_url=BASE)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with build(stt=["book a visit"]) as running:
        yield running


def read_until(socket: WebSocketTestSession, kind: str) -> dict[str, Any]:
    """Read frames until a JSON message of this type arrives (binary audio is skipped)."""
    while True:
        frame = socket.receive()
        if frame.get("text") is not None:
            message: dict[str, Any] = json.loads(frame["text"])
            if message["type"] == kind:
                return message


def test_the_page_and_its_scripts_are_served_with_a_strict_content_security_policy(
    client: TestClient,
) -> None:
    for path, media in (
        ("/", "text/html"),
        ("/app.js", "text/javascript"),
        ("/app.css", "text/css"),
        ("/playback.js", "text/javascript"),
        ("/capture-worklet.js", "text/javascript"),
    ):
        response = client.get(path)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith(media)
        assert "default-src 'none'" in response.headers["content-security-policy"]
        assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    ("origin", "host", "allowed"),
    [
        ("http://localhost:8765", "localhost:8765", True),
        ("http://127.0.0.1:8765", "127.0.0.1:8765", True),
        ("http://[::1]:8765", "[::1]:8765", True),
        (None, "localhost:8765", False),
        ("http://localhost:8765", None, False),
        ("http://evil.example", "localhost:8765", False),
        ("http://evil.example", "evil.example", False),
        ("http://localhost:9999", "localhost:8765", False),
    ],
)
def test_only_a_page_served_by_this_server_may_open_the_socket(
    origin: str | None, host: str | None, allowed: bool
) -> None:
    assert origin_allowed(origin, host) is allowed


def test_a_socket_without_a_local_origin_is_refused(client: TestClient) -> None:
    for headers in (
        {"host": "localhost:8765"},
        {"origin": "http://evil.example", "host": "localhost:8765"},
    ):
        with (
            pytest.raises(WebSocketDisconnect) as refused,
            client.websocket_connect("/ws", headers=headers),
        ):
            pass
        assert refused.value.code == 1008


def test_a_whole_call_greeting_turn_reply_and_metrics(client: TestClient) -> None:
    with client.websocket_connect("/ws", headers=ORIGIN) as socket:
        assert read_until(socket, "ready")["sample_rate"] == 24000
        read_until(socket, "reply_done")
        socket.send_text(json.dumps({"type": "playback_done"}))
        for _ in range(6):
            socket.send_bytes(speech_frame())
        for _ in range(9):
            socket.send_bytes(silence_frame())
        assert read_until(socket, "transcript")["text"] == "book a visit"
        assert read_until(socket, "reply")["text"] == "Booked. Anything else?"
        assert "first_answer_audio_ms" in read_until(socket, "metrics")
        socket.send_text(json.dumps({"type": "hangup"}))


def test_a_second_caller_is_told_the_line_is_busy(client: TestClient) -> None:
    with client.websocket_connect("/ws", headers=ORIGIN) as first:
        read_until(first, "ready")
        with client.websocket_connect("/ws", headers=ORIGIN) as second:
            busy = read_until(second, "error")
            assert busy["code"] == "busy"
        first.send_text(json.dumps({"type": "hangup"}))


def test_garbage_from_the_browser_is_ignored_and_the_call_goes_on(client: TestClient) -> None:
    with client.websocket_connect("/ws", headers=ORIGIN) as socket:
        read_until(socket, "ready")
        socket.send_text("not json")
        socket.send_text(json.dumps(["a", "list"]))
        socket.send_text(json.dumps({"type": "mystery"}))
        read_until(socket, "reply_done")
        socket.send_text(json.dumps({"type": "hangup"}))


def test_a_worker_that_dies_mid_call_is_restarted_once_then_the_call_ends_politely() -> None:
    with (
        build("crash_on_synth") as crashing,
        crashing.websocket_connect("/ws", headers=ORIGIN) as socket,
    ):
        assert read_until(socket, "error")["code"] == "worker_restarted"  # told once
        ended = read_until(socket, "error")  # it dies again: no third try
        assert (ended["code"], ended["message"]) == ("ended", WORKER_GAVE_UP)
        assert socket.receive()["type"] == "websocket.close"


def test_a_worker_that_dies_once_mid_call_is_restarted_and_the_call_goes_on(tmp_path: Path) -> None:
    worker = fake_worker("crash_first", ["book a visit"], state=tmp_path / "launches")
    app = create_voice_app(worker, build_agent, silence_ms=200, max_utterance_ms=30_000)
    with (
        TestClient(app, base_url=BASE) as client,
        client.websocket_connect("/ws", headers=ORIGIN) as socket,
    ):
        assert read_until(socket, "error")["code"] == "worker_restarted"
        read_until(socket, "reply_done")  # the apology, spoken by the new worker
        socket.send_text(json.dumps({"type": "playback_done"}))
        for _ in range(6):
            socket.send_bytes(speech_frame())
        for _ in range(9):
            socket.send_bytes(silence_frame())
        assert read_until(socket, "reply")["text"] == "Booked. Anything else?"
        socket.send_text(json.dumps({"type": "hangup"}))


def test_a_worker_left_dead_by_a_call_is_started_again_for_the_next_one(tmp_path: Path) -> None:
    worker = fake_worker("crash_first", state=tmp_path / "launches", crashes=2)
    app = create_voice_app(worker, build_agent, silence_ms=200, max_utterance_ms=30_000)
    with TestClient(app, base_url=BASE) as client:
        with client.websocket_connect("/ws", headers=ORIGIN) as first:
            while read_until(first, "error")["code"] != "ended":
                pass
        assert not worker.alive
        with client.websocket_connect("/ws", headers=ORIGIN) as second:
            assert read_until(second, "ready")["sample_rate"] == 24000
            read_until(second, "reply_done")  # the third process works
            second.send_text(json.dumps({"type": "hangup"}))


def test_a_worker_that_cannot_be_started_for_a_call_says_why_and_closes(tmp_path: Path) -> None:
    worker = fake_worker("restart_missing", state=tmp_path / "launches")
    app = create_voice_app(worker, build_agent, silence_ms=200, max_utterance_ms=30_000)
    with TestClient(app, base_url=BASE) as client:
        worker.kill_process()
        deadline = time.monotonic() + 10
        while worker.alive and time.monotonic() < deadline:  # the server's reader sees it end
            time.sleep(0.02)
        assert not worker.alive
        with client.websocket_connect("/ws", headers=ORIGIN) as socket:
            error = read_until(socket, "error")
            assert (error["code"], "make voice-models" in error["message"]) == (
                "worker_unavailable",
                True,
            )
            assert socket.receive()["type"] == "websocket.close"


def build_with(agent: StubAgent, stt: list[str]) -> TestClient:
    def factory() -> tuple[CallAgent, str]:
        return agent, "Hello there."

    return TestClient(
        create_voice_app(fake_worker("ok", stt), factory, silence_ms=200, max_utterance_ms=30_000),
        base_url=BASE,
    )


def speak_one_turn(socket: WebSocketTestSession) -> None:
    read_until(socket, "reply_done")
    socket.send_text(json.dumps({"type": "playback_done"}))
    for _ in range(6):
        socket.send_bytes(speech_frame())
    for _ in range(9):
        socket.send_bytes(silence_frame())


def test_an_agent_failure_tells_the_caller_closes_the_socket_and_frees_the_line() -> None:
    def boom(_text: str) -> str:
        raise RuntimeError("model timeout")

    with build_with(StubAgent(boom), ["hi", "hi"]) as client:
        with client.websocket_connect("/ws", headers=ORIGIN) as socket:
            speak_one_turn(socket)
            assert "went wrong" in read_until(socket, "error")["message"]
            assert socket.receive()["type"] == "websocket.close"
        with client.websocket_connect("/ws", headers=ORIGIN) as again:
            assert read_until(again, "ready")["sample_rate"] == 24000  # not "busy"
            again.send_text(json.dumps({"type": "hangup"}))


def test_a_call_that_cannot_be_set_up_says_why_and_closes() -> None:
    def factory() -> tuple[CallAgent, str]:
        raise CallSetupFailed("The scheduling system is not available: no route")

    app = create_voice_app(fake_worker(), factory, silence_ms=200, max_utterance_ms=30_000)
    with (
        TestClient(app, base_url=BASE) as client,
        client.websocket_connect("/ws", headers=ORIGIN) as socket,
    ):
        error = read_until(socket, "error")
        assert (error["code"], "not available" in error["message"]) == ("call_setup_failed", True)
        assert socket.receive()["type"] == "websocket.close"


@pytest.mark.parametrize(
    "junk", ["[" * 100_000, "x" * 10_000, '{"type":"ptt","state":"down"}' + " " * 5000]
)
def test_an_oversized_or_deeply_nested_control_message_is_ignored(junk: str) -> None:
    with (
        build_with(StubAgent(), []) as client,
        client.websocket_connect("/ws", headers=ORIGIN) as socket,
    ):
        read_until(socket, "ready")
        socket.send_text(junk)
        read_until(socket, "reply_done")  # the call is still alive
        socket.send_text(json.dumps({"type": "hangup"}))
