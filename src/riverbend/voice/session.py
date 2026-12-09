"""One phone-style call: the browser, the speech worker and the agent core, joined (R-166).

State machine: LISTENING (microphone frames go to the worker) -> THINKING (a transcript arrived;
the agent core is working in a thread) -> SPEAKING (the reply is being synthesized and played)
-> LISTENING when the browser reports that playback finished. This is the half-duplex skeleton:
in THINKING and SPEAKING the microphone frames are dropped (R-167). Barge-in, holding phrases and
silence handling are later changes.
"""

from __future__ import annotations

import asyncio
import enum
import logging
from collections.abc import Callable, Coroutine
from typing import Any, Protocol

from riverbend.voice import protocol as p
from riverbend.voice.rendering import render_for_speech
from riverbend.voice.speech import sentences
from riverbend.voice.supervisor import WorkerProcess

MAX_MIC_CHUNK_BYTES = 64 * 1024
logger = logging.getLogger(__name__)


class CallAgent(Protocol):
    """What a call needs from the agent core: the same `handle` the text CLI uses."""

    def handle(self, text: str) -> str: ...
    def close(self) -> None: ...


class Browser(Protocol):
    async def send_json(self, payload: dict[str, Any]) -> None: ...
    async def send_audio(self, pcm: bytes) -> None: ...


class CallState(enum.StrEnum):
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    ENDED = "ended"


class VoiceSession:
    def __init__(
        self,
        worker: WorkerProcess,
        browser: Browser,
        agent: CallAgent,
        greeting: str,
        *,
        silence_ms: int,
        clock: Callable[[], float],
    ) -> None:
        self._worker, self._browser, self._agent = worker, browser, agent
        self._greeting = greeting
        self._silence_ms = silence_ms
        self._clock = clock
        self.state = CallState.SPEAKING
        self._mode = "auto"
        self._pending: set[int] = set()
        self.ended = asyncio.Event()
        self._handling: asyncio.Future[str] | None = None
        self._turn: dict[str, int] = {}
        self._first_audio: dict[int, int] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    # -- browser side --------------------------------------------------------------------------
    async def start(self) -> None:
        ready = self._worker.ready
        assert ready is not None  # the server starts the worker before any call
        await self._browser.send_json(
            {"type": "ready", "sample_rate": ready.tts_sample_rate, "mode": self._mode}
        )
        await self._say(self._greeting)

    async def on_microphone(self, pcm: bytes) -> None:
        if self.state is not CallState.LISTENING or len(pcm) > MAX_MIC_CHUNK_BYTES:
            return
        await self._worker.send(p.Audio(), pcm)

    async def on_control(self, message: dict[str, Any]) -> None:
        match message:
            case {"type": "mode", "mode": "auto" | "ptt" as mode} if (
                self.state is CallState.LISTENING
            ):
                self._mode = mode
                await self._worker.send(p.SetMode(mode=mode))
                await self._browser.send_json({"type": "mode", "mode": mode})
            case {"type": "ptt", "state": "down" | "up" as key} if (
                self.state is CallState.LISTENING and self._mode == "ptt"
            ):
                await self._worker.send(p.Ptt(state=key))
            case {"type": "playback_done"} if (
                self.state is CallState.SPEAKING and not self._pending
            ):
                await self._listen_again()

    # -- worker side ---------------------------------------------------------------------------
    async def pump(self) -> None:
        """Handle worker messages until the worker is gone (raises WorkerUnavailable)."""
        while self.state is not CallState.ENDED:
            message, payload = await self._worker.receive()
            await self._on_worker(message, payload)

    async def _on_worker(self, message: p.Message, payload: bytes) -> None:
        match message:
            case p.SpeechStart():
                await self._browser.send_json({"type": "speech_start"})
            case p.TurnDiscarded():
                await self._browser.send_json({"type": "ignored", "reason": message.reason})
            case p.Transcript():
                await self._on_transcript(message)
            case p.AudioOut(id=request) if request in self._pending:
                await self._browser.send_audio(payload)
            case p.SynthDone(id=request) if request in self._pending:
                await self._on_synth_done(message)
            case p.WorkerError():
                await self._on_worker_error(message)

    async def _on_transcript(self, message: p.Transcript) -> None:
        if self.state is not CallState.LISTENING:
            return
        if not message.text:
            await self._browser.send_json({"type": "ignored", "reason": "nothing_heard"})
            return
        self.state = CallState.THINKING
        self._turn = {
            "endpoint_ms": self._silence_ms if self._mode == "auto" else 0,
            "stt_ms": message.stt_ms,
            "audio_ms": message.audio_ms,
        }
        await self._browser.send_json({"type": "state", "state": "thinking"})
        await self._browser.send_json({"type": "transcript", "text": message.text})
        self._spawn(self._respond(message.text))

    async def _respond(self, text: str) -> None:
        started = self._clock()
        # The thread cannot be interrupted, so a hang-up must not cancel the wait on it: `end`
        # closes the agent only once `handle` has finished (see `_close_agent_when_idle`).
        self._handling = asyncio.ensure_future(asyncio.to_thread(self._agent.handle, text))
        try:
            reply = await asyncio.shield(self._handling)
        except Exception as problem:  # noqa: BLE001 - reported to the caller, logged by type only
            logger.error("the agent failed on a spoken turn: %s", type(problem).__name__)
            await self.end("Something went wrong on our side. Please call again.")
            return
        self._turn["agent_ms"] = round((self._clock() - started) * 1000)
        await self._browser.send_json({"type": "reply", "text": reply})
        await self._say(reply)

    async def _say(self, text: str) -> None:
        self.state = CallState.SPEAKING
        await self._browser.send_json({"type": "state", "state": "speaking"})
        # Register every piece before the first is sent, so the call cannot look finished while
        # later pieces are still to be queued.
        spoken = render_for_speech(
            text
        )  # the page keeps the written reply; only the audio is rendered
        requests = [
            (self._worker.next_request_id(), piece) for piece in sentences(spoken) or [spoken]
        ]
        self._pending.update(request for request, _ in requests)
        for request, piece in requests:
            await self._worker.send(p.Synthesize(id=request, text=piece))

    async def _on_synth_done(self, message: p.SynthDone) -> None:
        self._pending.discard(message.id)
        self._first_audio.setdefault(message.id, message.first_audio_ms)
        if self._pending:
            return
        if self._turn:
            first = self._first_audio.get(min(self._first_audio), 0)
            self._turn["tts_first_ms"] = first
            self._turn["first_answer_audio_ms"] = sum(
                self._turn.get(key, 0)
                for key in ("endpoint_ms", "stt_ms", "agent_ms", "tts_first_ms")
            )
            await self._browser.send_json({"type": "metrics", **self._turn})
            self._turn, self._first_audio = {}, {}
        await self._browser.send_json({"type": "reply_done"})

    async def _on_worker_error(self, message: p.WorkerError) -> None:
        await self._browser.send_json(
            {"type": "error", "code": message.code, "message": message.message}
        )
        if message.code == "tts_failed" and message.id is not None:
            self._pending.discard(message.id)
            if not self._pending:
                await self._listen_again()

    async def _listen_again(self) -> None:
        await self._worker.send(p.Reset())
        self.state = CallState.LISTENING
        await self._browser.send_json({"type": "state", "state": "listening"})

    # -- lifecycle -----------------------------------------------------------------------------
    def _spawn(self, work: Coroutine[Any, Any, None]) -> None:
        task = asyncio.ensure_future(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def end(self, reason: str | None = None) -> None:
        """End the call once: tell the caller why, stop our tasks, close the agent, signal."""
        if self.state is CallState.ENDED:
            return
        if reason:
            await self._browser.send_json({"type": "error", "code": "ended", "message": reason})
        self.state = CallState.ENDED
        current = asyncio.current_task()
        for task in list(self._tasks):
            if task is not current:
                task.cancel()
        self._close_agent_when_idle()
        self.ended.set()

    def _close_agent_when_idle(self) -> None:
        """Close the agent after a turn still running in its thread has finished."""
        running = self._handling
        if running is None or running.done():
            self._agent.close()
            return

        def close(finished: asyncio.Future[str]) -> None:
            if not finished.cancelled():
                finished.exception()  # mark it retrieved; a late failure is not reported
            self._agent.close()

        running.add_done_callback(close)
