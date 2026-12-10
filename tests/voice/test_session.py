"""One call: browser, worker and agent joined (R-165, R-166, R-167). Real fake-worker subprocess."""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable
from typing import Any

import pytest

from riverbend.voice import protocol as p
from riverbend.voice.errors import WorkerUnavailable
from riverbend.voice.session import CallState, VoiceSession
from tests.voice.conftest import FakeBrowser, SpyWorker, eventually, fake_worker, run
from tests.voice.fakes import silence_frame, speech_frame
from tests.voice.stubs import FakeSleep, StubAgent


class Call:
    """A started call with a pump running; closes the worker when the scenario ends."""

    def __init__(
        self,
        worker: SpyWorker,
        agent: StubAgent,
        greeting: str,
        clock: Callable[[], float] = time.perf_counter,
        max_utterance_ms: int = 30_000,
        echo_guard_seconds: float = 0.0,  # the fake worker answers at once; real speech never does
    ) -> None:
        self.worker, self.agent = worker, agent
        self.sleep = FakeSleep()
        self.browser = FakeBrowser()
        self.session = VoiceSession(
            worker,
            self.browser,
            agent,
            greeting,
            silence_ms=200,
            clock=clock,
            max_utterance_ms=max_utterance_ms,
            sleep=self.sleep,
            echo_guard_seconds=echo_guard_seconds,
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

    def segment_ids(self) -> list[int]:
        """The request ids of the reply segments the page was told about, in order."""
        return [int(m["id"]) for m in self.browser.of_type("segment")]

    async def played(self, *played_ms: int) -> None:
        """Report playback progress for the segments in order, as the page does."""
        ids = self.segment_ids()
        entries = [{"id": i, "played_ms": ms} for i, ms in zip(ids, played_ms, strict=False)]
        await self.session.on_control({"type": "progress", "segments": entries})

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
    word_ms: int = 10,
    clock: Callable[[], float] = time.perf_counter,
    max_utterance_ms: int = 30_000,
    echo_guard_seconds: float = 0.0,
) -> Call:
    async def go() -> Call:
        call = Call(
            fake_worker(mode, stt, word_ms=word_ms),
            agent or StubAgent(),
            greeting,
            clock,
            max_utterance_ms,
            echo_guard_seconds,
        )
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


def test_the_microphone_stays_open_while_the_agent_speaks() -> None:
    async def steps(call: Call) -> None:
        await call.browser.wait_for("reply_done")  # the greeting is still "playing"
        assert call.session.state is CallState.SPEAKING
        before = call.worker.microphone_chunks()
        await call.session.on_microphone(speech_frame())
        assert call.worker.microphone_chunks() == before + 1

    scenario_call(steps)


def test_the_microphone_stays_open_while_the_agent_is_thinking() -> None:
    release = threading.Event()

    def slow(_text: str) -> str:
        assert release.wait(10)
        return "Done."

    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("transcript")
        assert call.session.state is CallState.THINKING
        before = call.worker.microphone_chunks()
        await call.session.on_microphone(speech_frame())
        assert call.worker.microphone_chunks() == before + 1
        release.set()
        await call.browser.wait_for("reply")

    scenario_call(steps, stt=["hi"], agent=StubAgent(slow))


def test_microphone_audio_is_not_sent_after_the_call_has_ended_or_when_a_chunk_is_too_big() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.session.on_microphone(speech_frame() * 200)  # over 64 KiB
        assert call.worker.microphone_chunks() == 0
        await call.session.on_microphone(speech_frame())  # a normal chunk goes through
        assert call.worker.microphone_chunks() == 1
        await call.session.end()
        await call.session.on_microphone(speech_frame())
        assert call.worker.microphone_chunks() == 1

    scenario_call(steps)


def test_a_click_is_reported_as_ignored_and_the_agent_is_not_called() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say(voiced=1, silent=9)
        assert (await call.browser.wait_for("ignored"))["reason"] == "too_short"

    call = scenario_call(steps, stt=["unused"])
    assert call.agent.heard == []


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
        assert [m for m, _ in call.worker.sent if isinstance(m, p.Ptt)] == []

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
            worker,
            browser,
            StubAgent(),
            "Hello.",
            silence_ms=200,
            clock=time.perf_counter,
            echo_guard_seconds=0.0,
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


def test_a_hang_up_mid_reply_does_not_leak_into_the_next_call() -> None:
    """The worker is shared: what the first call left queued must not reach the second."""

    async def go() -> tuple[FakeBrowser, int]:
        worker = fake_worker(stt=["hello"])
        first_browser, second_browser = FakeBrowser(), FakeBrowser()
        long_reply = StubAgent("One two three. Four five six. Seven eight nine. Ten eleven twelve.")
        first = VoiceSession(
            worker,
            first_browser,
            long_reply,
            "Hello.",
            silence_ms=200,
            clock=time.perf_counter,
            echo_guard_seconds=0.0,
        )
        try:
            await worker.start()
            pump = asyncio.create_task(first.pump())
            await first.start()
            await first_browser.wait_for("reply_done")
            await first.on_control({"type": "playback_done"})
            for _ in range(6):
                await first.on_microphone(speech_frame())
            for _ in range(9):
                await first.on_microphone(silence_frame())
            await first_browser.wait_for("reply")  # four sentences are now queued in the worker
            await first.end()
            pump.cancel()
            await asyncio.gather(pump, return_exceptions=True)

            second = VoiceSession(
                worker,
                second_browser,
                StubAgent(),
                "Welcome back now.",
                silence_ms=200,
                clock=time.perf_counter,
                echo_guard_seconds=0.0,
            )
            pump = asyncio.create_task(second.pump())
            await second.start()
            await second_browser.wait_for("reply_done")
            await eventually(lambda: len(second_browser.audio) >= 3)
            pump.cancel()
            await asyncio.gather(pump, return_exceptions=True)
            return second_browser, 3
        finally:
            await worker.stop()

    browser, words = run(go)
    assert len(browser.audio) == words  # only its own greeting, three words
    assert len(browser.of_type("reply_done")) == 1


def test_ending_a_call_tells_the_caller_first_signals_once_and_is_safe_to_repeat() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.session.end("The line is going down.")
        await call.session.end("again")
        assert call.session.ended.is_set()
        assert [m["message"] for m in call.browser.of_type("error")] == ["The line is going down."]

    scenario_call(steps)


def test_a_hang_up_mid_turn_closes_the_agent_only_after_its_turn_finishes() -> None:
    release = threading.Event()

    def slow(_text: str) -> str:
        assert release.wait(10)
        return "Too late."

    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("transcript")
        await eventually(lambda: call.session._handling is not None)
        await call.session.end()
        assert not call.agent.closed  # the thread is still inside `handle`
        release.set()
        await eventually(lambda: call.agent.closed)

    scenario_call(steps, stt=["hi"], agent=StubAgent(slow))


def test_the_caller_hears_the_reply_rendered_for_the_ear_and_the_page_keeps_the_written_text() -> (
    None
):
    written = "You're booked for Monday 14 December at 12:00 PM MST. Your code is SGPMHB10."

    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply_done", count=2)
        spoken = [m.text for m, _ in call.worker.sent if isinstance(m, p.Synthesize)]
        assert "twelve noon Mountain Time" in spoken[1]
        assert "S as in Sierra" in spoken[2]
        assert not any(char.isdigit() for text in spoken for char in text)
        assert (
            call.browser.of_type("reply")[0]["text"] == written
        )  # the page shows what was written

    scenario_call(steps, stt=["hi"], agent=StubAgent(written))
