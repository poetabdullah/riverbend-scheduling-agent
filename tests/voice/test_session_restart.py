"""The speech worker dies during a call: it is started once more, the patient is told once, what
was in flight is dropped or asked again, and a second loss ends the call (A-46; R-162, R-206 to
R-209; rows CL-12, CL-60 to CL-64). The fake worker is a real subprocess that speaks the real
protocol; a test kills it from outside, or uses a mode that crashes on its first synthesis."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from riverbend.voice import protocol as p
from riverbend.voice.lifecycle import ASK_AGAIN, GOODBYE, WORKER_GAVE_UP, WORKER_RESTARTED
from riverbend.voice.session import CallState
from tests.voice.conftest import fake_worker, run
from tests.voice.stubs import StubAgent, make_pending
from tests.voice.test_session import Call
from tests.voice.test_session_interruptions import (
    CODE_REPLY,
    LONG,
    WORD_MS,
    SlowAgent,
    hear_reply,
    read_back_agent,
    report,
    synthesized,
)

TIMEOUT = 30.0


def run_call(
    steps: Callable[[Call], Awaitable[None]],
    tmp_path: Path,
    *,
    mode: str = "ok",
    stt: list[str] | None = None,
    agent: StubAgent | None = None,
    crashes: int = 1,
    word_ms: int = 10,
) -> Call:
    async def go() -> Call:
        worker = fake_worker(
            mode, stt, word_ms=word_ms, state=tmp_path / "launches", crashes=crashes
        )
        call = Call(worker, agent or StubAgent(), "Hello there.", time.perf_counter, 30_000)
        try:
            await call.open()
            await asyncio.wait_for(steps(call), TIMEOUT)
        finally:
            await call.close()
        return call

    return run(go)


def said(call: Call, count: int) -> str:
    """The last `count` pieces sent to the worker, as one string."""
    return " ".join(m.text for m in synthesized(call)[-count:])


async def lose_the_worker(call: Call) -> None:
    """Kill the worker and wait until the page has been told."""
    before = len(call.browser.of_type("error"))
    call.worker.kill_process()
    notice = await call.browser.wait_for("error", count=before + 1)
    assert notice["code"] == "worker_restarted"
    assert notice["message"] == WORKER_RESTARTED


def spoken_ids(call: Call) -> list[int]:
    return [m.id for m in synthesized(call)]


# ----- while listening: the call goes on with the same agent (CL-12, CL-61) --------------------
def test_a_worker_lost_while_listening_is_restarted_and_the_call_goes_on(tmp_path: Path) -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.sleep.until_waiting(8.0)  # the silence clock is running
        await lose_the_worker(call)
        await call.browser.wait_for("reply_done", count=2)  # the apology, from the new worker
        assert said(call, 2) == f"{WORKER_RESTARTED} {ASK_AGAIN}"
        assert call.sleep.waiting == []  # nothing counts as silence while it speaks
        assert call.browser.of_type("stop")  # the page dropped what it had queued
        assert [m["message"] for m in call.browser.of_type("error")] == [WORKER_RESTARTED]  # once
        await call.session.on_control({"type": "playback_done"})
        await call.sleep.until_waiting(8.0)  # and the clock starts again once it is listening
        await call.say()  # the new worker hears and recognises
        await call.browser.wait_for("reply")
        assert call.agent.heard == ["book it"]
        assert not call.agent.closed  # the same agent, state kept
        assert call.agent.events.count("voice_worker_restarted") == 1
        launches = [m for m, _ in call.worker.sent if isinstance(m, p.Hello)]
        assert len(launches) == 2

    run_call(steps, tmp_path, stt=["book it"])


def test_request_ids_never_repeat_across_a_restart(tmp_path: Path) -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await lose_the_worker(call)
        await call.browser.wait_for("reply_done", count=2)
        ids = spoken_ids(call)
        assert len(ids) == len(set(ids)) >= 3  # the greeting and the two lines of the apology
        assert ids == sorted(ids)
        segments = call.segment_ids()
        assert segments == sorted(set(segments))  # the page is told of each segment once

    run_call(steps, tmp_path)


def test_a_restart_in_push_to_talk_mode_puts_the_new_worker_in_that_mode(tmp_path: Path) -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.session.on_control({"type": "mode", "mode": "ptt"})
        await call.browser.wait_for("mode")
        await lose_the_worker(call)
        await call.browser.wait_for("reply_done", count=2)
        modes = [m.mode for m, _ in call.worker.sent if isinstance(m, p.SetMode)]
        assert modes == ["ptt", "ptt"]

    run_call(steps, tmp_path)


# ----- while speaking (CL-60) ------------------------------------------------------------------
def test_a_worker_lost_while_speaking_trims_the_history_and_asks_the_patient_again(
    tmp_path: Path,
) -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await lose_the_worker(call)
        await call.browser.wait_for("reply_done", count=3)
        assert call.agent.trimmed == [""]  # nothing of the reply had played
        assert said(call, 2) == f"{WORKER_RESTARTED} {ASK_AGAIN}"
        await call.session.on_control({"type": "playback_done"})
        assert call.session.state is CallState.LISTENING

    run_call(steps, tmp_path, stt=["tell me more"], agent=StubAgent(LONG), word_ms=WORD_MS)


def test_a_read_back_cut_by_a_restart_is_asked_again_and_a_yes_must_be_said_afresh(
    tmp_path: Path,
) -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await lose_the_worker(call)
        await call.browser.wait_for("reply_done", count=3)
        agent = call.agent
        assert (agent.interrupted, len(agent.restated)) == (1, 1)
        assert "let me say that again" in said(call, 4).casefold()
        assert said(call, 4).startswith(WORKER_RESTARTED)
        assert agent.pending is not None  # armed for a yes said after this read-back
        assert agent.heard == ["book it"]  # no yes reached the agent in between

    run_call(
        steps, tmp_path, stt=["book it", "yes"], agent=read_back_agent("Booked."), word_ms=WORD_MS
    )


def test_a_read_back_already_heard_is_asked_again_too_when_the_worker_is_lost_while_listening(
    tmp_path: Path,
) -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await report(call, 2, 4500, 1400)  # every detail and most of the question were heard
        await call.session.on_control({"type": "playback_done"})
        assert call.session.state is CallState.LISTENING
        await lose_the_worker(call)
        await call.browser.wait_for("reply_done", count=3)
        assert len(call.agent.restated) == 1  # a yes said into the dead worker would be stale
        assert "let me say that again" in said(call, 4).casefold()

    run_call(steps, tmp_path, stt=["book it"], agent=read_back_agent("Booked."), word_ms=WORD_MS)


def test_a_confirmation_code_cut_by_a_restart_is_said_again(tmp_path: Path) -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await lose_the_worker(call)
        await call.browser.wait_for("reply_done", count=3)
        spoken = said(call, 3)
        assert "confirmation code again" in spoken
        assert "S as in Sierra" in spoken
        await call.session.end()
        assert "code_not_delivered" in call.agent.events  # until it has been heard in full

    run_call(steps, tmp_path, stt=["book it"], agent=StubAgent(CODE_REPLY), word_ms=WORD_MS)


def test_an_emergency_message_cut_by_a_restart_is_said_again(tmp_path: Path) -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await lose_the_worker(call)
        await call.browser.wait_for("reply_done", count=3)
        assert said(call, 3).startswith(WORKER_RESTARTED)
        assert said(call, 3).endswith("Let me say that again. Please call nine one one now.")

    agent = StubAgent("Please call nine one one now.")
    agent.safety = True
    run_call(steps, tmp_path, stt=["help"], agent=agent, word_ms=WORD_MS)


def test_a_goodbye_being_said_when_the_worker_dies_just_ends_the_call(tmp_path: Path) -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply_done", count=2)  # the goodbye, still "playing"
        assert said(call, 2) == GOODBYE
        call.worker.kill_process()
        await call.session.ended.wait()
        assert "voice_worker_restarted" not in call.agent.events
        assert call.browser.of_type("error") == []

    run_call(steps, tmp_path, stt=["bye"], word_ms=WORD_MS)


# ----- while thinking (CL-62) ------------------------------------------------------------------
def test_a_turn_in_flight_when_the_worker_dies_is_forgotten_and_the_patient_asked_again(
    tmp_path: Path,
) -> None:
    async def steps(call: Call) -> None:
        agent = call.agent
        assert isinstance(agent, SlowAgent)
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("transcript")
        assert call.session.state is CallState.THINKING
        await lose_the_worker(call)  # the loss is noticed while the agent still thinks
        agent.release.set()  # the thread finishes while the new worker is loading
        await call.browser.wait_for("reply_done", count=2)
        assert said(call, 2) == f"{WORKER_RESTARTED} {ASK_AGAIN}"
        assert call.browser.of_type("reply") == []  # the answer to the lost turn is never shown
        assert agent.rollbacks == 1
        assert "turn_forgotten_on_restart" in agent.events

    run_call(steps, tmp_path, stt=["book tuesday"], agent=SlowAgent())


def test_a_commit_that_ran_while_the_worker_died_is_still_told_after_the_apology(
    tmp_path: Path,
) -> None:
    async def steps(call: Call) -> None:
        agent = call.agent
        assert isinstance(agent, SlowAgent)
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("transcript")
        await lose_the_worker(call)
        agent.release.set()
        reply = await call.browser.wait_for("reply")
        assert reply["text"] == f"{WORKER_RESTARTED} Booked it for Tuesday."
        await call.browser.wait_for("reply_done", count=2)
        assert agent.rollbacks == 0  # the change stands, so its result is spoken

    run_call(steps, tmp_path, stt=["book tuesday"], agent=SlowAgent(commit=True))


def test_a_read_back_pending_after_a_forgotten_turn_is_asked_again(tmp_path: Path) -> None:
    async def steps(call: Call) -> None:
        agent = call.agent
        assert isinstance(agent, SlowAgent)
        agent.pending = make_pending()  # a read-back was waiting when the patient spoke
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("transcript")
        await lose_the_worker(call)
        agent.release.set()
        await call.browser.wait_for("reply_done", count=2)
        assert len(agent.restated) == 1
        assert "let me say that again" in said(call, 4).casefold()

    run_call(steps, tmp_path, stt=["hmm let me think"], agent=SlowAgent())


# ----- a second loss, a failed restart, and the count per call (CL-12, CL-63) -------------------
def test_a_second_loss_in_the_same_call_ends_it_with_a_fixed_line_and_closes_the_agent(
    tmp_path: Path,
) -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await lose_the_worker(call)
        await call.browser.wait_for("reply_done", count=2)
        call.worker.kill_process()  # the restarted worker dies too
        await asyncio.wait_for(call.session.ended.wait(), TIMEOUT)
        ended = call.browser.of_type("error")[-1]
        assert (ended["code"], ended["message"]) == ("ended", WORKER_GAVE_UP)
        assert call.session.state is CallState.ENDED
        assert call.agent.closed
        assert call.agent.events.count("voice_worker_restarted") == 1  # no third try
        assert "voice_worker_gave_up" in call.agent.events
        assert len([m for m, _ in call.worker.sent if isinstance(m, p.Hello)]) == 2

    run_call(steps, tmp_path)


def test_a_worker_that_crashes_again_on_its_first_words_ends_the_call(tmp_path: Path) -> None:
    async def steps(call: Call) -> None:
        await asyncio.wait_for(call.session.ended.wait(), TIMEOUT)
        assert call.browser.of_type("error")[-1]["message"] == WORKER_GAVE_UP
        assert call.agent.closed

    run_call(steps, tmp_path, mode="crash_first", crashes=2)


def test_a_worker_that_will_not_start_again_ends_the_call_with_the_fixed_line(
    tmp_path: Path,
) -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        call.worker.kill_process()
        await asyncio.wait_for(call.session.ended.wait(), TIMEOUT)
        ended = call.browser.of_type("error")[-1]
        assert (ended["code"], ended["message"]) == ("ended", WORKER_GAVE_UP)
        assert not call.worker.alive
        assert call.agent.closed
        assert "voice_worker_gave_up" in call.agent.events

    run_call(steps, tmp_path, mode="restart_missing")


def test_the_restart_count_belongs_to_the_call_not_the_worker(tmp_path: Path) -> None:
    async def go() -> None:
        worker = fake_worker(state=tmp_path / "launches")
        first = Call(worker, StubAgent(), "Hello there.")
        await first.open()
        await first.finish_greeting()
        await lose_the_worker(first)
        await first.browser.wait_for("reply_done", count=2)
        await first.session.end()
        assert first.pump is not None
        first.pump.cancel()
        await asyncio.gather(first.pump, return_exceptions=True)

        second = Call(worker, StubAgent(), "Welcome back.")  # the same worker, a new call
        second.pump = asyncio.create_task(second.session.pump())
        try:
            await second.session.start()
            await second.finish_greeting()
            await lose_the_worker(second)  # its own one restart
            await second.browser.wait_for("reply_done", count=2)
            assert second.session.state is CallState.SPEAKING
            ids = [m.id for m, _ in worker.sent if isinstance(m, p.Synthesize)]
            assert len(ids) == len(set(ids))  # unique across both calls and three launches
        finally:
            await second.close()

    run(go)


# ----- the browser and the mic while the models load (CL-64) -----------------------------------
def test_microphone_audio_and_controls_are_dropped_while_a_new_worker_loads(
    tmp_path: Path,
) -> None:
    async def go() -> None:
        worker = fake_worker(state=tmp_path / "launches")
        call = Call(worker, StubAgent(), "Hello there.")
        await call.open()
        try:
            await call.finish_greeting()
            call.session._worker_up.clear()  # as `_on_worker_lost` does while restarting
            before = len(worker.sent)
            await call.session.on_microphone(b"\x00\x00" * 512)
            await call.session.on_control({"type": "mode", "mode": "ptt"})
            await call.session.on_control({"type": "progress", "segments": []})  # still heard
            assert len(worker.sent) == before
        finally:
            call.session._worker_up.set()
            await call.close()

    run(go)
