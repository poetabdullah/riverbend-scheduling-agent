"""Noise, echo and unclear speech through the session.

Over the assistant's voice, and for half a second after it, a transcript under three words or one
made mostly of the assistant's own words is not the patient. A transcript heard with low confidence
is never passed on as content: the patient is asked to say it again. Each patient line is shown on
the page once.
"""

from __future__ import annotations

from riverbend.voice.lifecycle import UNCLEAR
from tests.voice.stubs import StubAgent
from tests.voice.test_session import Call, scenario_call
from tests.voice.test_session_interruptions import (
    LONG,
    WORD_MS,
    SlowAgent,
    hear_reply,
    synthesized,
    talk_over,
)
from tests.voice.test_session_lifecycle import spoke


def reasons(call: Call) -> list[str]:
    return [m["reason"] for m in call.browser.of_type("ignored")]


def shown(call: Call) -> list[str]:
    """The patient's lines as the page shows them, in order."""
    return [m["text"] for m in call.browser.of_type("transcript")]


# ----- over the assistant's voice -------------------------------------------------------------
def test_two_words_over_the_assistant_are_not_the_patient_the_reply_goes_on() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await talk_over(call)
        await call.browser.wait_for("unduck")
        assert reasons(call) == ["short_or_echo"]
        assert not call.browser.of_type("stop")
        assert call.agent.heard == ["tell me more"]  # the two words never reached the agent

    scenario_call(
        steps, stt=["tell me more", "hello there"], agent=StubAgent(LONG), word_ms=WORD_MS
    )


def test_the_assistants_own_words_picked_up_by_the_microphone_are_not_the_patient() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await talk_over(call)
        await call.browser.wait_for("unduck")
        assert reasons(call) == ["short_or_echo"]  # four words, all of them the assistant's own
        assert call.agent.heard == ["tell me more"]

    scenario_call(
        steps,
        stt=["tell me more", "second part here third"],
        agent=StubAgent(LONG),
        word_ms=WORD_MS,
    )


def test_three_words_of_their_own_over_the_assistant_are_a_real_interruption() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await talk_over(call)
        await call.browser.wait_for("stop")
        await call.browser.wait_for("reply", count=2)
        assert call.agent.heard[-1] == "no I disagree"

    scenario_call(
        steps, stt=["tell me more", "no I disagree"], agent=StubAgent(LONG), word_ms=WORD_MS
    )


def test_an_emergency_over_the_assistant_is_never_ignored_however_short() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await talk_over(call)
        await call.browser.wait_for("stop")
        await call.browser.wait_for("reply", count=2)
        assert call.agent.heard[-1] == "chest pain"  # two words, and it still reaches the agent

    scenario_call(steps, stt=["tell me more", "chest pain"], agent=StubAgent(LONG), word_ms=WORD_MS)


def test_a_short_line_in_the_half_second_after_the_reply_is_the_tail_not_the_patient() -> None:
    def run(seconds_after: float) -> StubAgent:
        now = [0.0]

        async def steps(call: Call) -> None:
            await hear_reply(call)
            now[0] = 100.0
            await call.session.on_control({"type": "playback_done"})
            now[0] = 100.0 + seconds_after
            await call.say()
            if seconds_after < 0.5:
                await call.browser.wait_for("ignored")
            else:
                await call.browser.wait_for("reply", count=2)

        call = scenario_call(
            steps,
            stt=["tell me more", "yes please"],
            agent=StubAgent(LONG),
            word_ms=WORD_MS,
            clock=lambda: now[0],
            echo_guard_seconds=0.5,
        )
        assert isinstance(call.agent, StubAgent)
        return call.agent

    assert run(0.3).heard == ["tell me more"]  # inside the half second: ignored
    assert run(0.7).heard == ["tell me more", "yes please"]  # after it: the patient's answer


# ----- unclear speech -------------------------------------------------------------------------
def test_a_low_confidence_transcript_is_never_passed_on_the_patient_is_asked_again() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply_done", count=2)
        assert spoke(call, UNCLEAR)
        assert call.agent.heard == []  # not as content, not at all
        assert call.agent.events == ["unclear_speech"]
        assert reasons(call) == ["unclear"]
        assert shown(call) == []  # nor shown as something the patient said

    scenario_call(steps, stt=["~0.3|fish is not very"], word_ms=WORD_MS)


def test_a_transcript_at_the_confidence_threshold_is_trusted() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply")
        assert call.agent.heard == ["book a visit please"]

    scenario_call(steps, stt=["~0.5|book a visit please"], agent=StubAgent("Which day?"))


def test_an_emergency_heard_with_low_confidence_still_reaches_the_agent() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply")
        assert call.agent.heard == ["I cannot breathe"]
        assert "unclear_speech" not in call.agent.events

    scenario_call(steps, stt=["~0.2|I cannot breathe"], agent=StubAgent("Call 911 now."))


def test_unclear_speech_over_the_assistant_is_ignored_the_reply_goes_on() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await talk_over(call)
        await call.browser.wait_for("unduck")
        assert reasons(call) == ["unclear"]
        assert not call.browser.of_type("stop")
        assert call.agent.heard == ["tell me more"]

    scenario_call(
        steps,
        stt=["tell me more", "~0.2|something quite unclear indeed"],
        agent=StubAgent(LONG),
        word_ms=WORD_MS,
    )


def test_unclear_speech_while_the_agent_thinks_is_not_merged_into_its_turn() -> None:
    async def steps(call: Call) -> None:
        agent = call.agent
        assert isinstance(agent, SlowAgent)
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("transcript")
        await talk_over(call)
        await call.browser.wait_for("ignored")
        agent.release.set()
        await call.browser.wait_for("reply")
        assert agent.heard == ["book tuesday"]
        assert agent.rollbacks == 0

    scenario_call(
        steps,
        stt=["book tuesday", "~0.2|garbled words here"],
        agent=SlowAgent(),
        word_ms=WORD_MS,
    )


# ----- each patient line is shown once --------------------------------------------------------
def test_a_patient_line_is_shown_once_in_an_ordinary_turn() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply")
        assert shown(call) == ["tell me more please"]

    scenario_call(steps, stt=["tell me more please"], agent=StubAgent("Of course."))


def test_an_interrupting_line_is_shown_once_not_again_when_its_turn_starts() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await talk_over(call)
        await call.browser.wait_for("reply", count=2)
        assert shown(call) == ["tell me more", "no I disagree"]

    scenario_call(
        steps, stt=["tell me more", "no I disagree"], agent=StubAgent(LONG), word_ms=WORD_MS
    )


def test_a_line_held_over_a_commit_is_shown_once_not_again_when_it_is_answered() -> None:
    async def steps(call: Call) -> None:
        agent = call.agent
        assert isinstance(agent, SlowAgent)
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("transcript")
        await talk_over(call)
        await call.browser.wait_for("transcript", count=2)
        agent.release.set()
        await call.browser.wait_for("reply_done", count=2)
        await call.session.on_control({"type": "playback_done"})
        await call.browser.wait_for("reply", count=2)  # the held words are answered now
        assert shown(call) == ["book tuesday please", "actually make it Friday"]

    scenario_call(
        steps,
        stt=["book tuesday please", "actually make it Friday"],
        agent=SlowAgent(commit=True),
        word_ms=WORD_MS,
    )


def test_a_goodbye_is_shown_once() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply_done", count=2)
        assert shown(call) == ["okay bye bye now"]
        assert synthesized(call)  # and the fixed goodbye was said

    scenario_call(steps, stt=["okay bye bye now"], word_ms=WORD_MS)
