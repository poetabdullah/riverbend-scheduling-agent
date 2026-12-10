"""Record voice-call transcripts from live runs (manual; costs model calls).

`make voice-transcripts` runs two scripted calls through the real pipeline: the voice server, the
real speech worker (VAD, Parakeet, Kokoro) and the real agent against the live model. The patient is
a synthetic voice (the same Kokoro engine speaks the patient's lines), so the transcripts prove the
wiring and the latency, not recognition of a real caller. Each call is written to
`transcripts/voice/` as text with a timestamp for every line and the latency of every turn.

Prices are the published ones read on 10 December 2026 (platform.claude.com, pricing page), per
million tokens for claude-sonnet-5-5: input 2.00, output 10.00, cache write (5 minutes) 2.50, cache
read 0.10. The key is read from `.env` by the same loader the app uses and is never printed.
`--noisy` records one extra booking call with noise and the assistant's own voice mixed into the
microphone, and reports whether any false turn was taken.
"""

from __future__ import annotations

import json
import statistics
import sys
import threading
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
ECHO_GAIN = 0.25  # the assistant's voice in the microphone, against its own level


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
    ignored: dict[str, int] = field(
        default_factory=dict
    )  # what the voice layer set aside, by reason
    noisy: bool = False  # noise and the assistant's own voice were mixed into the microphone
    expected: int = 0  # how many lines the patient was scripted to say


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
    if call.noisy:
        heard = sum(1 for line in call.lines if line.who == "Patient")
        ignored = ", ".join(f"{n} x {why}" for why, n in sorted(call.ignored.items())) or "none"
        out += [
            "## Noise and echo",
            "",
            "White noise about 10 dB below the patient's speech was added to every patient line, "
            "and the assistant's own voice was fed back into the microphone at about a quarter of "
            "its level, as a speaker next to a microphone would.",
            "",
            f"- The patient said {call.expected} lines; the voice layer treated {heard} as turns "
            f"({'no false turns' if heard == call.expected else 'FALSE OR MISSING TURNS'}).",
            f"- Set aside by the voice layer, by reason: {ignored}.",
            "",
        ]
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
NOISY = (
    "03-booking-with-noise-and-echo",
    "A patient books by voice in a noisy room, with the assistant's voice in the microphone",
    [
        "Hi, I'd like to book a follow up visit next week in the afternoon.",
        "The first one works. It's for me. My name is Jordan Smith, and I was born on "
        "March fourth, nineteen eighty five.",
        "Yes, please go ahead.",
        "Okay, thank you. That's all.",
    ],
)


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


def echo_of(audio: bytes, rng: Any) -> bytes:  # pragma: no cover - needs numpy and a live call
    """The assistant's 24 kHz audio as the microphone would hear it: 16 kHz, quieter, noisy."""
    import numpy as np

    samples = np.frombuffer(audio, dtype="<i2").astype(np.float32)
    if len(samples) < 3:
        return b""
    positions = np.linspace(0, len(samples) - 1, len(samples) * 2 // 3)
    heard = np.interp(positions, np.arange(len(samples)), samples) * ECHO_GAIN
    heard += rng.normal(0, 150, len(heard))
    return np.clip(heard, -32768, 32767).astype("<i2").tobytes()


def play_with_echo(socket: Any, audio: list[bytes], rng: Any) -> None:  # pragma: no cover
    """Take as long as the reply takes to play, feeding it back into the microphone as it goes, so
    the echo ends when the assistant stops and never runs into the patient's next line."""
    heard = echo_of(b"".join(audio), rng)
    audio.clear()
    for at in range(0, len(heard), FRAME_BYTES):
        socket.send_bytes(heard[at : at + FRAME_BYTES])
        time.sleep(FRAME_BYTES / 2 / 16_000)  # one frame of 16 kHz audio lasts 32 ms


def patient_audio(  # pragma: no cover - needs the speech models
    tts: Any, text: str, rng: Any = None
) -> bytes:
    """The patient's line as 16 kHz mono PCM followed by a second of silence. With a random
    generator, white noise about 10 dB below the speech is added."""
    import numpy as np

    pieces: list[bytes] = []

    def collect(pcm: bytes) -> bool:
        pieces.append(pcm)
        return True

    tts.synthesize(text, collect)
    samples = np.frombuffer(b"".join(pieces), dtype="<i2").astype(np.float32)
    positions = np.linspace(0, len(samples) - 1, len(samples) * 2 // 3)
    speech = np.interp(positions, np.arange(len(samples)), samples)
    if rng is not None:
        speech = speech + rng.normal(0, np.sqrt(np.mean(speech**2) / 10), len(speech))
    pcm = np.clip(speech, -32768, 32767).astype("<i2").tobytes()
    tail = bytes(FRAME_BYTES) * SILENCE_FRAMES
    if rng is not None:
        tail = np.clip(rng.normal(0, 150, len(tail) // 2), -32768, 32767).astype("<i2").tobytes()
    return pcm + tail


def on_message(  # pragma: no cover - the live call loop
    msg: dict[str, Any],
    now: float,
    call: Call,
    socket: Any,
    queue: list[str],
    tts: Any,
    rng: Any = None,
) -> None:
    kind = msg["type"]
    print(f"[{now:6.1f}] {kind} {msg.get('state') or msg.get('reason') or ''}", flush=True)
    if kind == "ignored":
        call.ignored[msg["reason"]] = call.ignored.get(msg["reason"], 0) + 1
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
        audio = patient_audio(tts, queue.pop(0), rng)
        for at in range(0, len(audio), FRAME_BYTES):
            socket.send_bytes(audio[at : at + FRAME_BYTES])


def run_call(  # pragma: no cover - the live call
    app: Any, title: str, patient_lines: list[str], tts: Any, noisy: bool = False
) -> Call:
    import numpy as np
    from fastapi.testclient import TestClient
    from starlette.websockets import WebSocketDisconnect

    from riverbend.voice.lifecycle import GOODBYE

    call = Call(title, datetime.now(UTC).strftime("%d %B %Y %H:%M UTC"))
    call.noisy, call.expected = noisy, len(patient_lines)
    rng = np.random.default_rng(20261210) if noisy else None
    headers = {"origin": "http://localhost:8765", "host": "localhost:8765"}
    queue = list(patient_lines)
    reply_audio: list[bytes] = []
    started = time.monotonic()
    with (
        TestClient(app, base_url="http://localhost:8765") as client,
        client.websocket_connect("/ws", headers=headers) as socket,
    ):
        # receive() blocks for ever if the server goes quiet: end the call after four minutes.
        watchdog = threading.Timer(240, lambda: socket.close(1000))
        watchdog.daemon = True
        watchdog.start()
        try:
            while time.monotonic() - started < 600:
                frame = socket.receive()
                if frame.get("type") == "websocket.close":
                    break  # the server hung up after the goodbye
                text = frame.get("text")
                if text is not None:
                    now = time.monotonic() - started
                    message = json.loads(text)
                    if noisy and message["type"] == "reply_done":
                        play_with_echo(
                            socket, reply_audio, rng
                        )  # the page plays it, the mic hears it
                    on_message(message, now, call, socket, queue, tts, rng)
                elif noisy and frame.get("bytes"):
                    reply_audio.append(frame["bytes"])  # played back as echo, in real time
        except WebSocketDisconnect:
            pass
    if not queue and call.lines and call.lines[-1].who == "Patient":
        closing = Line(time.monotonic() - started, "Assistant", GOODBYE, "fixed, no model call")
        call.lines.append(closing)
    return call


def main(argv: Sequence[str] | None = None) -> int:  # pragma: no cover - needs models, a key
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
    noisy_only = "--noisy" in (argv if argv is not None else sys.argv[1:])
    for name, title, patient_lines in [NOISY] if noisy_only else scenarios(seed):
        before = Totals(**vars(totals))
        worker = WorkerProcess([sys.executable, "-m", "riverbend.voice.worker"], env)
        app = create_voice_app(worker, build, silence_ms=700, max_utterance_ms=30_000)
        call = run_call(app, title, patient_lines, tts, noisy=noisy_only)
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
