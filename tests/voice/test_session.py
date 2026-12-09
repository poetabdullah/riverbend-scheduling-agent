"""One call: browser, worker and agent joined (R-165, R-166, R-167). Real fake-worker subprocess."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import Any

import pytest

from riverbend.voice.errors import WorkerUnavailable
from riverbend.voice.session import CallState, VoiceSession
from riverbend.voice.supervisor import WorkerProcess
from tests.voice.conftest import FakeBrowser, fake_worker, run
from tests.voice.fakes import silence_frame, speech_frame


class StubAgent:
    def __init__(self, reply: str | Callable[[str], str] = "Booked. Anything else?") -> None:
        self.reply = reply
        self.heard: list[str] = []
        self.closed = False

    def handle(self, text: str) -> str:
        self.heard.append(text)
        return self.reply(text) if callable(self.reply) else self.reply

    def close(self) -> None:
        self.closed = True


class Call:
    """A started call with a pump running; closes the worker when the scenario ends."""

    def __init__(self, worker: WorkerProcess, agent: StubAgent, greeting: str) -> None:
        self.worker, self.agent = worker, agent
        self.browser = FakeBrowser()
        self.session = VoiceSession(
            worker, self.browser, agent, greeting, silence_ms=200, clock=time.perf_counter
        )
        self.pump: asyncio.Task[None] | None = None

    async def open(self) -> None:
        await self.worker.start()
        self.pump = asyncio.create_task(self.session.pump())
        await self.session.start()

    async def finish_greeting(self) -> None:
        await self.browser.wait_for("reply_done")
        await self.session.on_control({"type": "playback_done"})
        await self.browser.wait_for("state", count=2)  # speaking, then listening
        assert self.session.state is CallState.LISTENING

    async def say(self, voiced: int = 6, silent: int = 9) -> None:
        for _ in range(voiced):
            await self.session.on_microphone(speech_frame())
        for _ in range(silent):
            await self.session.on_microphone(silence_frame())

    async def close(self) -> None:
        await self.session.end()
        if self.pump:
            self.pump.cancel()
            await asyncio.gather(self.pump, return_exceptions=True)
        await self.worker.stop()


def scenario_call(
    steps: Callable[[Call], Any],
    *,
    stt: list[str] | None = None,
    agent: StubAgent | None = None,
    mode: str = "ok",
    greeting: str = "Hello there.",
) -> Call:
    async def go() -> Call:
        call = Call(fake_worker(mode, stt), agent or StubAgent(), greeting)
        try:
            await call.open()
            await steps(call)
        finally:
            await call.close()
        return call

    return run(go)


def test_the_call_opens_with_a_spoken_greeting_and_then_listens() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        assert call.browser.of_type("ready") == [
            {"type": "ready", "sample_rate": 24000, "mode": "auto"}
        ]
        assert call.browser.audio  # the greeting reached the browser as audio

    scenario_call(steps)


def test_a_spoken_turn_goes_through_the_agent_and_comes_back_as_speech() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        assert (await call.browser.wait_for("transcript"))["text"] == "book a follow up"
        reply = await call.browser.wait_for("reply")
        assert reply["text"] == "Booked. Anything else?"
        await call.browser.wait_for("reply_done", count=2)
        await call.browser.wait_for("metrics")

    call = scenario_call(steps, stt=["book a follow up"])
    assert call.agent.heard == ["book a follow up"]
    metrics = call.browser.of_type("metrics")[0]
    assert metrics["endpoint_ms"] == 200
    assert metrics["first_answer_audio_ms"] == sum(
        metrics[key] for key in ("endpoint_ms", "stt_ms", "agent_ms", "tts_first_ms")
    )
    assert call.agent.closed


def test_a_long_reply_is_spoken_a_sentence_at_a_time_and_ends_once() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply_done", count=2)

    call = scenario_call(
        steps, stt=["hello"], agent=StubAgent("First sentence. Second one here. Third!")
    )
    assert len(call.browser.of_type("reply_done")) == 2  # the greeting and the reply


def test_microphone_audio_is_dropped_while_the_agent_is_speaking() -> None:
    async def steps(call: Call) -> None:
        await call.browser.wait_for("reply_done")  # the greeting is still "playing": not listening
        assert call.session.state is CallState.SPEAKING
        await call.say()
        await asyncio.sleep(0.3)
        assert call.browser.of_type("transcript") == []

    scenario_call(steps, stt=["should not be heard"])


def test_a_pause_with_nothing_recognized_is_ignored_and_the_agent_is_not_called() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        assert (await call.browser.wait_for("ignored"))["reason"] == "nothing_heard"
        assert call.session.state is CallState.LISTENING

    call = scenario_call(steps, stt=[])
    assert call.agent.heard == []


def test_push_to_talk_ends_the_turn_on_release_and_has_no_metrics_endpoint_wait() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.session.on_control({"type": "mode", "mode": "ptt"})
        assert (await call.browser.wait_for("mode"))["mode"] == "ptt"
        await call.session.on_control({"type": "ptt", "state": "down"})
        await call.say(voiced=0, silent=5)  # silence is part of a held turn in this mode
        await call.session.on_control({"type": "ptt", "state": "up"})
        assert (await call.browser.wait_for("transcript"))["text"] == "held"
        await call.browser.wait_for("metrics")

    call = scenario_call(steps, stt=["held"])
    assert call.browser.of_type("metrics")[0]["endpoint_ms"] == 0


def test_the_push_to_talk_key_does_nothing_in_automatic_mode() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.session.on_control({"type": "ptt", "state": "down"})
        await call.say(voiced=0, silent=5)
        await call.session.on_control({"type": "ptt", "state": "up"})
        await asyncio.sleep(0.3)
        assert call.browser.of_type("transcript") == []

    scenario_call(steps, stt=["unused"])


def test_the_mode_cannot_change_while_the_agent_is_speaking() -> None:
    async def steps(call: Call) -> None:
        await call.browser.wait_for("reply_done")
        await call.session.on_control({"type": "mode", "mode": "ptt"})
        assert call.browser.of_type("mode") == []

    scenario_call(steps)


def test_an_agent_failure_ends_the_call_with_a_message_and_no_details() -> None:
    def boom(_text: str) -> str:
        raise RuntimeError("secret internals")

    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        error = await call.browser.wait_for("error")
        assert "secret" not in error["message"]
        assert call.session.state is CallState.ENDED

    call = scenario_call(steps, stt=["hi"], agent=StubAgent(boom))
    assert call.agent.closed


def test_a_failed_synthesis_is_shown_and_the_call_goes_back_to_listening() -> None:
    async def steps(call: Call) -> None:
        await call.browser.wait_for("error")
        assert call.session.state is CallState.LISTENING

    call = scenario_call(steps, greeting="please explode")
    assert call.browser.of_type("error")[0]["code"] == "tts_failed"


def test_a_worker_that_dies_during_the_call_surfaces_from_the_pump() -> None:
    async def go() -> None:
        worker = fake_worker("crash_on_synth")
        browser = FakeBrowser()
        session = VoiceSession(
            worker, browser, StubAgent(), "Hello.", silence_ms=200, clock=time.perf_counter
        )
        try:
            await worker.start()
            pump = asyncio.create_task(session.pump())
            await session.start()
            with pytest.raises(WorkerUnavailable, match="exit code 7"):
                await asyncio.wait_for(pump, 15)
        finally:
            await worker.stop()

    run(go)


def test_microphone_chunks_larger_than_the_limit_are_dropped() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.session.on_microphone(speech_frame() * 200)  # over 64 KiB
        await call.say()
        await call.browser.wait_for("reply")  # the agent has answered, so it has been called
        assert call.agent.heard == ["ok"]

    scenario_call(steps, stt=["ok"])
