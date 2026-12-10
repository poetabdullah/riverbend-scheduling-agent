"""Record voice-call transcripts from live runs (manual; costs model calls).

`make voice-transcripts` runs two scripted calls through the real pipeline: the voice server, the
real speech worker (VAD, Parakeet, Kokoro) and the real agent against the live model. The patient is
a synthetic voice (the same Kokoro engine speaks the patient's lines), so the transcripts prove the
wiring and the latency, not recognition of a real caller. Each call is written to
`transcripts/voice/` as text with a timestamp for every line and the latency of every turn.

Prices are the published ones read on 10 December 2026 (platform.claude.com, pricing page), per
million tokens for claude-sonnet-5-5: input 2.00, output 10.00, cache write (5 minutes) 2.50, cache
read 0.10. The key is read from `.env` by the same loader the app uses and is never printed.
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PRICE_PER_MTOK = {"input": 2.00, "output": 10.00, "cache_write": 2.50, "cache_read": 0.10}
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "transcripts" / "voice"
FRAME_BYTES = 1024  # 512 samples of 16 kHz mono 16-bit audio, the page's frame size
SILENCE_FRAMES = 30  # about one second of silence ends the patient's turn


@dataclass
class Totals:
    calls: int = 0
    input: int = 0
    output: int = 0
    cache_write: int = 0
    cache_read: int = 0

    def add(self, input: int, output: int, cache_write: int, cache_read: int) -> None:
        self.calls += 1
        self.input += input
        self.output += output
        self.cache_write += cache_write
        self.cache_read += cache_read

    def cost_usd(self) -> float:
        per = PRICE_PER_MTOK
        return (
            self.input * per["input"]
            + self.output * per["output"]
            + self.cache_write * per["cache_write"]
            + self.cache_read * per["cache_read"]
        ) / 1_000_000


@dataclass
class Line:
    at: float  # seconds from the start of the call
    who: str  # "Patient" or "Assistant"
    text: str
    note: str = ""


@dataclass
class Turn:
    endpoint_ms: int = 0
    stt_ms: int = 0
    agent_ms: int = 0
    tts_first_ms: int = 0
    first_answer_audio_ms: int = 0


@dataclass
class Call:
    title: str
    started: str
    lines: list[Line] = field(default_factory=list)
    turns: list[Turn] = field(default_factory=list)
    usage: Totals = field(default_factory=Totals)


def percentile(values: Sequence[int], fraction: float) -> int:
    """The value at this fraction of the sorted list (nearest rank), 0 for an empty list."""
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(fraction * (len(ordered) - 1))))]


def latency_table(turns: Sequence[Turn]) -> list[str]:
    """Markdown rows: each turn, then the median and worst of the model turns."""
    rows = [
        "| Turn | Wait for silence | Recognition | Agent | Speech first audio "
        "| First answer audio |",
        "|---|---|---|---|---|---|",
    ]
    for number, turn in enumerate(turns, 1):
        rows.append(
            f"| {number} | {turn.endpoint_ms} ms | {turn.stt_ms} ms | {turn.agent_ms} ms "
            f"| {turn.tts_first_ms} ms | {turn.first_answer_audio_ms} ms |"
        )
    answers = [t.first_answer_audio_ms for t in turns]
    if answers:
        rows.append(
            f"| median / worst | | | | | {int(statistics.median(answers))} ms / {max(answers)} ms |"
        )
    return rows


def render(call: Call, model: str) -> str:
    out = [
        f"# {call.title}",
        "",
        f"- Source: a live run on {call.started} of the whole voice pipeline: the voice "
        "server, the real speech worker (Silero VAD, Parakeet, Kokoro) and the agent against "
        f"`{model}`.",
        "- The patient is a synthetic voice (Kokoro speaks the patient's lines); the patient's "
        "words below are what the speech recogniser heard. All patients are fictional.",
        "- Times are seconds from the start of the call. Lines marked fixed are said by the voice "
        "layer without a model call.",
        "",
    ]
    for line in call.lines:
        note = f" _({line.note})_" if line.note else ""
        out.append(f"**[{line.at:6.1f} s] {line.who}:** {line.text}{note}")
        out.append("")
    out += ["## Latency per turn", "", *latency_table(call.turns), ""]
    out += [
        "## Model use for this call",
        "",
        f"{call.usage.calls} model calls; input {call.usage.input} tokens, output "
        f"{call.usage.output}, cache write {call.usage.cache_write}, cache read "
        f"{call.usage.cache_read}; about ${call.usage.cost_usd():.3f} at the published prices.",
        "",
    ]
    return "\n".join(out)


# --- the live part: needs the speech models, an API key and money ---------------------------
def scenarios(seed: dict[str, Any]) -> list[tuple[str, str, list[str]]]:  # pragma: no cover
    plan = str(seed["insurance"]["acceptedPlans"][1])
    return [
        (
            "01-book-and-reschedule",
            "A patient books a follow-up visit by voice, then moves it",
            [
                "Hi, I'd like to book a follow up visit next week in the afternoon.",
                "The first one works. It's for me. My name is Jordan Smith, and I was born on "
                "March fourth, nineteen eighty five.",
                "Yes, please go ahead.",
                "Actually, could I move that to a different day? Maybe Wednesday.",
                "The first one is fine.",
                "Yes, that's right.",
                "No, that's all, thank you. Goodbye.",
            ],
        ),
        (
            "02-insurance-and-parking",
            "A patient asks about insurance and parking by voice",
            [
                f"Hello, do you take {plan}?",
                "Great. And where do I park when I come in?",
                "Okay, thank you. That's all.",
            ],
        ),
    ]


class CountingModel:  # pragma: no cover - wraps the live model to count its use
    def __init__(self, totals: Totals, model_id: str) -> None:
        import os

        from riverbend.agent.factory import anthropic_model

        self._totals = totals
        self._inner = anthropic_model(model_id, os.environ)

    def complete(self, **kwargs: Any) -> Any:
        reply = self._inner.complete(**kwargs)
        use = reply.usage
        self._totals.add(
            use.input_tokens, use.output_tokens, use.cache_write_tokens, use.cache_read_tokens
        )
        return reply


def patient_audio(tts: Any, text: str) -> bytes:  # pragma: no cover - needs the speech models
    """The patient's line as 16 kHz mono PCM followed by a second of silence."""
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


def on_message(  # pragma: no cover - the live call loop
    msg: dict[str, Any], now: float, call: Call, socket: Any, queue: list[str], tts: Any
) -> None:
    kind = msg["type"]
    if kind == "reply":
        call.lines.append(Line(now, "Assistant", msg["text"]))
    elif kind == "transcript":
        call.lines.append(Line(now, "Patient", msg["text"]))
    elif kind == "metrics":
        call.turns.append(Turn(**{name: int(msg.get(name, 0)) for name in vars(Turn())}))
    elif kind == "reply_done":
        socket.send_text(json.dumps({"type": "playback_done"}))
    elif kind == "error":
        call.lines.append(Line(now, "Assistant", msg["message"], "error"))
    elif kind == "state" and msg["state"] == "listening" and queue:
        audio = patient_audio(tts, queue.pop(0))
        for at in range(0, len(audio), FRAME_BYTES):
            socket.send_bytes(audio[at : at + FRAME_BYTES])


def run_call(app: Any, title: str, patient_lines: list[str], tts: Any) -> Call:  # pragma: no cover
    from fastapi.testclient import TestClient
    from starlette.websockets import WebSocketDisconnect

    from riverbend.voice.lifecycle import GOODBYE

    call = Call(title, datetime.now(UTC).strftime("%d %B %Y %H:%M UTC"))
    headers = {"origin": "http://localhost:8765", "host": "localhost:8765"}
    queue = list(patient_lines)
    started = time.monotonic()
    with (
        TestClient(app, base_url="http://localhost:8765") as client,
        client.websocket_connect("/ws", headers=headers) as socket,
    ):
        try:
            while time.monotonic() - started < 600:
                frame = socket.receive()
                if frame.get("type") == "websocket.close":
                    break  # the server hung up after the goodbye
                text = frame.get("text")
                if text is not None:  # audio frames carry bytes and are not needed here
                    now = time.monotonic() - started
                    on_message(json.loads(text), now, call, socket, queue, tts)
        except WebSocketDisconnect:
            pass
    if not queue and call.lines and call.lines[-1].who == "Patient":
        closing = Line(time.monotonic() - started, "Assistant", GOODBYE, "fixed, no model call")
        call.lines.append(closing)
    return call


def main() -> int:  # pragma: no cover - needs models, a key and live calls
    import os
    import secrets

    from riverbend.agent.client import ApiClient
    from riverbend.agent.factory import http_client, model_name
    from riverbend.agent.orchestrator import Agent
    from riverbend.agent.prompt import load_system_prompt
    from riverbend.clock import SystemClock
    from riverbend.config import load_env
    from riverbend.voice.config import default_models_dir
    from riverbend.voice.server import create_voice_app
    from riverbend.voice.supervisor import WorkerProcess
    from riverbend.voice.worker.engines import ModelPaths, SherpaKokoro

    report = load_env()
    if not report.has_credentials:
        print(report.explain())
        return 2
    seed = json.loads((ROOT / "data" / "seed.json").read_text(encoding="utf-8"))
    paths = ModelPaths(default_models_dir())
    paths.require()
    tts = SherpaKokoro(paths)
    model_id = model_name(None, os.environ)
    http = http_client(None)  # one in-process API for both calls
    totals = Totals()

    def build() -> tuple[Agent, str]:
        client = ApiClient(http, f"voice-{secrets.token_urlsafe(16)}")
        agent = Agent(
            CountingModel(totals, model_id),
            client,
            SystemClock(),
            load_system_prompt(),
            pending_ttl_minutes=10,
        )
        return agent, f"Hello, this is the {client.clinic_info()['name']} scheduling assistant."

    env = {k: os.environ[k] for k in ("PATH", "HOME", "RIVERBEND_VOICE_MODELS") if k in os.environ}
    OUT.mkdir(parents=True, exist_ok=True)
    for name, title, patient_lines in scenarios(seed):
        before = Totals(**vars(totals))
        worker = WorkerProcess([sys.executable, "-m", "riverbend.voice.worker"], env)
        app = create_voice_app(worker, build, silence_ms=700, max_utterance_ms=30_000)
        call = run_call(app, title, patient_lines, tts)
        call.usage = Totals(
            totals.calls - before.calls,
            totals.input - before.input,
            totals.output - before.output,
            totals.cache_write - before.cache_write,
            totals.cache_read - before.cache_read,
        )
        (OUT / f"{name}.md").write_text(render(call, model_id), encoding="utf-8")
        print(f"{name}: {call.usage.calls} model calls, ${call.usage.cost_usd():.3f}")
    print(f"total: {totals.calls} model calls, ${totals.cost_usd():.3f}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
