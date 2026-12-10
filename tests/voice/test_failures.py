"""What the voice layer does when speech or the agent fails (A-51; R-184, R-187, R-230 to R-234;
rows CL-13, CL-14, CL-65 to CL-69). Real session, fake worker; the fake engine fails on any
sentence that contains the word "explode". Nothing an engine or the API says reaches the page."""

from __future__ import annotations

from riverbend.agent.client import ApiProblem
from riverbend.voice import protocol as p
from riverbend.voice.failures import (
    AGENT_FAILED,
    RECOGNITION_FAILED,
    SPEECH_PROBLEM,
    SYNTHESIS_FAILED,
    SYNTHESIS_FAILED_WITH_CODE,
    worker_error_notice,
)
from riverbend.voice.session import CallState
from tests.voice.conftest import eventually
from tests.voice.stubs import StubAgent
from tests.voice.test_session import Call, scenario_call
from tests.voice.test_session_interruptions import SlowAgent

CODE_THAT_FAILS = "Booked for Wednesday. Your code is SGPMHB10 explode. Anything else?"


def shown(call: Call, kind: str) -> list[str]:
    return [str(m.get("text") or m.get("message")) for m in call.browser.of_type(kind)]


async def back_to_listening(call: Call) -> None:
    """The failure was shown; the call is listening once whatever did play has been played (the
    page reports that with playback_done, as it does for any reply)."""
    await call.browser.wait_for("error")
    await eventually(lambda: call.session.state is CallState.LISTENING or not call.session._pending)
    if call.session.state is CallState.SPEAKING:
        await call.session.on_control({"type": "playback_done"})
    await eventually(lambda: call.session.state is CallState.LISTENING)


# ----- synthesis fails (R-184, R-230, R-233) -------------------------------------------------
def test_a_greeting_that_cannot_be_spoken_is_sent_as_text_with_a_notice_and_the_call_goes_on() -> (
    None
):
    async def steps(call: Call) -> None:
        await back_to_listening(call)
        kinds = [m["type"] for m in call.browser.messages if m["type"] in ("reply", "error")]
        assert kinds == ["reply", "error"]  # the text first, then why it was not spoken

    call = scenario_call(steps, greeting="Hello, please explode.")
    assert shown(call, "reply") == ["Hello, please explode."]
    assert shown(call, "error") == [SYNTHESIS_FAILED]
    assert "synthesizer" not in shown(call, "error")[0]  # the engine's own words stay inside


def test_a_reply_that_cannot_be_spoken_is_not_sent_twice_and_the_next_turn_is_heard() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await back_to_listening(call)
        await call.say()  # the call goes on: the patient is heard again
        await eventually(lambda: len(call.agent.heard) == 2)

    call = scenario_call(
        steps,
        stt=["book it", "thanks"],
        agent=StubAgent("Sorry, explode."),
    )
    assert shown(call, "reply") == ["Sorry, explode.", "Sorry, explode."]  # one per turn
    assert shown(call, "error") == [SYNTHESIS_FAILED] * 2


def test_several_sentences_failing_give_one_notice_and_one_copy_of_the_text() -> None:
    async def steps(call: Call) -> None:
        await eventually(lambda: call.session.state is CallState.LISTENING)
        assert call.session.state is CallState.LISTENING

    call = scenario_call(steps, greeting="One explode. Two explode. Three explode.")
    assert shown(call, "reply") == ["One explode. Two explode. Three explode."]
    assert shown(call, "error") == [SYNTHESIS_FAILED]


def test_a_code_that_could_not_be_spoken_is_on_the_page_and_recorded_as_not_delivered() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await back_to_listening(call)
        assert "code_not_delivered" not in call.agent.events  # decided when the call ends
        await call.session.end()
        assert call.agent.events.count("code_not_delivered") == 1

    call = scenario_call(steps, stt=["book it"], agent=StubAgent(CODE_THAT_FAILS))
    assert "SGPMHB10" in shown(call, "reply")[0]  # the code is written on the page
    assert shown(call, "error") == [SYNTHESIS_FAILED_WITH_CODE]


def test_a_failure_on_a_sentence_without_a_code_does_not_mark_a_code_undelivered() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("error")
        await call.session.end()

    call = scenario_call(steps, stt=["hello"], agent=StubAgent("Sorry, explode."))
    assert "code_not_delivered" not in call.agent.events


def test_a_synthesis_failure_for_a_reply_that_was_already_cancelled_is_ignored() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await eventually(lambda: call.session.state is CallState.THINKING)
        stale = p.WorkerError(code="tts_failed", message="late", id=999)
        await call.session._on_worker_error(stale)
        assert call.session.state is CallState.THINKING  # not flipped back to listening
        assert not call.browser.of_type("error")
        agent.release.set()
        await call.browser.wait_for("reply_done", count=2)

    agent = SlowAgent()
    scenario_call(steps, stt=["book it"], agent=agent)


# ----- other worker errors (R-233) -----------------------------------------------------------
def test_an_unrecognised_worker_error_shows_a_general_line_and_the_call_goes_on() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        engine_text = "KeyError: '/Users/x/models/tts.onnx'"
        await call.session._on_worker_error(
            p.WorkerError(code="thread_failed", message=engine_text)
        )
        assert call.session.state is CallState.LISTENING
        assert not call.session.ended.is_set()

    call = scenario_call(steps)
    assert shown(call, "error") == [SPEECH_PROBLEM]


def test_a_recognition_failure_shows_a_fixed_line_and_never_the_engines_text() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.session._on_worker_error(p.WorkerError(code="stt_failed", message="onnx: bad"))
        assert call.session.state is CallState.LISTENING
        await call.sleep.until_waiting(8.0)  # the silence clock runs again

    call = scenario_call(steps)
    assert shown(call, "error") == [RECOGNITION_FAILED]


def test_every_notice_is_a_fixed_line_that_names_no_file_class_or_code_path() -> None:
    lines = [
        worker_error_notice(code, has_code=with_code)
        for code in ("stt_failed", "tts_failed", "thread_failed", "bad_header", "anything")
        for with_code in (False, True)
    ]
    for line in lines:
        assert line.endswith((".", "page."))
        assert not any(token in line for token in ("Error", "Exception", "/", "onnx", "_"))
    assert AGENT_FAILED not in lines  # a turn failure is told by `end`, not as a notice


# ----- the agent fails during a turn: the API is down mid-call (R-187, CL-14) -----------------
def test_the_api_going_down_during_a_turn_ends_the_call_and_closes_the_agent() -> None:
    def api_down(_text: str) -> str:
        raise ApiProblem(503, "api_unreachable", "connect to http://10.0.0.7:8000 refused", "x")

    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.session.ended.wait()
        assert call.agent.closed

    call = scenario_call(steps, stt=["book it"], agent=StubAgent(api_down))
    ended = [m for m in call.browser.of_type("error") if m["code"] == "ended"]
    assert [m["message"] for m in ended] == [AGENT_FAILED]
