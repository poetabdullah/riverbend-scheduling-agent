"""Check the whole voice path without a microphone or an API key (`make voice-smoke`).

It starts the real voice server on a free local port with the real speech worker (Silero VAD,
Parakeet, Kokoro, so `make voice-models` must have run) and the real agent core over the in-process
scheduling API, with a scripted model in place of Claude. It then does what the browser page does,
over a real WebSocket: loads the page, waits for the worker to report ready, hears the greeting,
sends one synthetic patient turn as 16 kHz audio and waits for the transcript, the reply and the
turn's timings. It prints one line per check and exits 0 only if all of them held. It calls no
hosted model and needs no key.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any

FRAME_BYTES = 1024  # 512 samples of 16 kHz mono 16-bit audio, the page's frame size
SILENCE_FRAMES = 30  # about a second of silence ends the patient's turn
PATIENT_LINE = "I would like to book a follow up visit."
REPLY = "Sure. Which day works for you?"
LIMIT_SECONDS = 180


def models_missing_message(root: Path) -> str:
    return f"The speech models are not in {root}. Run `make voice-models` first."


def free_port() -> int:  # pragma: no cover - asks the operating system for a port
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class Report:
    """One line per check; the run passes only if every check passed."""

    def __init__(self) -> None:
        self.failed: list[str] = []

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        print(f"{'ok  ' if ok else 'FAIL'} {name}" + (f" ({detail})" if detail else ""))
        if not ok:
            self.failed.append(name)
        return ok

    @property
    def passed(self) -> bool:
        return not self.failed


def patient_audio(tts: Any, text: str) -> bytes:  # pragma: no cover - needs the speech models
    """The line as 16 kHz mono PCM, then a second of silence."""
    import numpy as np

    pieces: list[bytes] = []

    def collect(pcm: bytes) -> bool:
        pieces.append(pcm)
        return True

    tts.synthesize(text, collect)
    samples = np.frombuffer(b"".join(pieces), dtype="<i2").astype(np.float32)
    positions = np.linspace(0, len(samples) - 1, len(samples) * 2 // 3)
    pcm = np.interp(positions, np.arange(len(samples)), samples).astype("<i2").tobytes()
    return pcm + bytes(FRAME_BYTES) * SILENCE_FRAMES


def start_server(app: Any, port: int) -> Any:  # pragma: no cover - starts a real server
    import uvicorn

    from riverbend.voice.server import MAX_WEBSOCKET_BYTES

    config = uvicorn.Config(
        app, host="127.0.0.1", port=port, log_level="warning", ws_max_size=MAX_WEBSOCKET_BYTES
    )
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True).start()
    deadline = time.monotonic() + 30
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    return server


def talk(url: str, origin: str, audio: bytes, report: Report) -> None:  # pragma: no cover
    """One call, as the page does it: greeting, one patient turn, the answer."""
    from websockets.sync.client import connect
    from websockets.typing import Origin

    seen: dict[str, dict[str, Any]] = {}
    sent = False
    started = time.monotonic()
    with connect(url, origin=Origin(origin), max_size=None, open_timeout=30) as socket_:
        while time.monotonic() - started < LIMIT_SECONDS and "metrics" not in seen:
            frame = socket_.recv(timeout=LIMIT_SECONDS)
            if isinstance(frame, bytes):
                continue
            message = json.loads(frame)
            seen.setdefault(message["type"], message)
            if message["type"] == "reply_done" and not sent:
                socket_.send(json.dumps({"type": "playback_done"}))  # the page finished playing
                for at in range(0, len(audio), FRAME_BYTES):
                    socket_.send(audio[at : at + FRAME_BYTES])
                sent = True
        socket_.send(json.dumps({"type": "hangup"}))
    ready = seen.get("ready", {})
    report.check(
        "the worker reported ready", "sample_rate" in ready, f"rate {ready.get('sample_rate')}"
    )
    report.check("the greeting was spoken", "reply_done" in seen)
    heard = str(seen.get("transcript", {}).get("text", ""))
    report.check("the patient's audio was recognised", "follow" in heard.lower(), repr(heard))
    report.check("the agent answered", seen.get("reply", {}).get("text") == REPLY)
    metrics = seen.get("metrics", {})
    total = int(metrics.get("first_answer_audio_ms", 0))
    report.check("the turn's timings arrived", total > 0, f"first answer audio {total} ms")


def main() -> int:  # pragma: no cover - needs the models
    from urllib.request import urlopen

    from riverbend.agent.client import ApiClient
    from riverbend.agent.factory import http_client
    from riverbend.agent.model import ModelReply, ScriptedModel
    from riverbend.agent.orchestrator import Agent
    from riverbend.agent.prompt import load_system_prompt
    from riverbend.clock import SystemClock
    from riverbend.voice.config import default_models_dir
    from riverbend.voice.main import worker_environment
    from riverbend.voice.server import create_voice_app
    from riverbend.voice.supervisor import WorkerProcess
    from riverbend.voice.worker.engines import ModelPaths, ModelsMissing, SherpaKokoro

    root = Path(os.environ.get("RIVERBEND_VOICE_MODELS") or default_models_dir())
    paths = ModelPaths(root)
    try:
        paths.require()
    except ModelsMissing:
        print(models_missing_message(root))
        return 2
    report = Report()
    http = http_client(None)

    def build() -> tuple[Agent, str]:
        client = ApiClient(http, "voice-smoke")
        model = ScriptedModel([ModelReply(text=REPLY)])
        agent = Agent(model, client, SystemClock(), load_system_prompt(), pending_ttl_minutes=10)
        return agent, f"Hello, this is the {client.clinic_info()['name']} scheduling assistant."

    worker = WorkerProcess(
        [sys.executable, "-m", "riverbend.voice.worker"], worker_environment(os.environ)
    )
    port = free_port()
    server = start_server(
        create_voice_app(worker, build, silence_ms=700, max_utterance_ms=30_000), port
    )
    report.check("the server started", bool(server.started), f"port {port}")
    with urlopen(f"http://127.0.0.1:{port}/", timeout=10) as page:
        html = page.read().decode()
        report.check("the page loads", page.status == 200 and "Start call" in html)
    talk(
        f"ws://127.0.0.1:{port}/ws",
        f"http://127.0.0.1:{port}",
        patient_audio(SherpaKokoro(paths), PATIENT_LINE),
        report,
    )
    server.should_exit = True
    print("PASS" if report.passed else "FAILED: " + ", ".join(report.failed))
    return 0 if report.passed else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
