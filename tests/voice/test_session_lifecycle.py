"""How a call ends, through the real session and a fake worker: a closing phrase, abuse, silence,
and an utterance that ran too long (A-39, A-44; R-176 to R-179; rows CL-02 to CL-06, CL-09,
CL-19, CL-24, CL-45 to CL-52). No model is called for any of them, and the silence clock runs on
fake time: a test fires the wait instead of waiting."""

from __future__ import annotations

import asyncio

import pytest

from riverbend.voice import protocol as p
from riverbend.voice.lifecycle import (
    ABUSE_CLOSING,
    ABUSE_WARNING,
    GOODBYE,
    REPROMPT,
    SILENCE_GOODBYE,
    TOO_LONG,
)
from riverbend.voice.rendering import render_for_speech
from riverbend.voice.session import CallState
from riverbend.voice.speech import sentences
from tests.voice.conftest import eventually
from tests.voice.stubs import StubAgent, make_pending
from tests.voice.test_session import Call, scenario_call
from tests.voice.test_session_interruptions import (
    CODE_REPLY,
    LONG,
    WORD_MS,
    SlowAgent,
    hear_reply,
    reply_with,
    report,
    synthesized,
    talk_over,
)


def spoke(call: Call, line: str) -> bool:
    """The last thing synthesized is exactly this fixed line, one request per sentence."""
    pieces = [p for written in sentences(line) for p in sentences(render_for_speech(written))]
    return [m.text for m in synthesized(call)][-len(pieces) :] == pieces


async def finish_reply(call: Call, replies: int) -> None:
    """The `replies`-th spoken line has been synthesized; the page reports it played out."""
    await call.browser.wait_for("reply_done", count=replies)
    await call.session.on_control({"type": "playback_done"})


# ----- a closing phrase (R-176) --------------------------------------------------------------
def test_a_closing_phrase_gets_one_goodbye_and_ends_the_call_after_it_has_played() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply_done", count=2)
        assert spoke(call, GOODBYE)
        assert not call.session.ended.is_set()  # not before the goodbye has played
        await call.session.on_control({"type": "playback_done"})
        assert call.session.ended.is_set()
        assert call.agent.heard == []  # no model call
        assert call.agent.events == ["call_closed_by_patient"]

    scenario_call(steps, stt=["Okay, bye."], word_ms=WORD_MS)


@pytest.mark.parametrize("text", ["that's all", "Yes, thanks, bye."])
def test_a_closing_phrase_with_a_read_back_pending_goes_to_the_agent_as_it_was_said(
    text: str,
) -> None:
    async def steps(call: Call) -> None:
        call.agent.pending = make_pending()
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply", count=1)
        assert call.agent.heard == [text]  # never turned into a "no", never a hang-up
        assert not call.session.ended.is_set()
        assert "call_closed_by_patient" not in call.agent.events

    scenario_call(steps, stt=[text], agent=StubAgent("Shall I go ahead and book it?"))


def test_no_thanks_is_not_a_goodbye_it_goes_to_the_agent() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply")
        assert call.agent.heard == ["no thanks"]
        assert not call.session.ended.is_set()

    scenario_call(steps, stt=["no thanks"], agent=StubAgent("Is there anything else?"))


def test_a_longer_request_with_a_closing_word_in_it_goes_to_the_agent() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply")
        assert call.agent.heard == ["I'm done with Monday, what about Tuesday"]

    scenario_call(
        steps, stt=["I'm done with Monday, what about Tuesday"], agent=StubAgent("Tuesday is open.")
    )


def test_a_closing_phrase_said_over_the_assistants_reply_stops_it_and_ends_the_call() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await talk_over(call)
        await call.browser.wait_for("stop")
        await finish_reply(call, 3)  # the goodbye
        assert call.session.ended.is_set()
        assert call.agent.heard == ["tell me more"]

    scenario_call(
        steps, stt=["tell me more", "okay bye bye now"], agent=StubAgent(LONG), word_ms=WORD_MS
    )


def test_the_agent_saying_goodbye_never_ends_the_call_by_itself() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply_done", count=2)
        await call.session.on_control({"type": "playback_done"})
        assert call.session.state is CallState.LISTENING
        assert not call.session.ended.is_set()

    scenario_call(steps, stt=["thanks for your help"], agent=StubAgent("Goodbye and take care."))


# ----- abuse (R-177) -------------------------------------------------------------------------
def test_abuse_gets_a_warning_the_first_time_and_ends_the_call_the_second() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply_done", count=2)
        assert spoke(call, ABUSE_WARNING)
        await call.session.on_control({"type": "playback_done"})
        assert call.session.state is CallState.LISTENING
        assert not call.session.ended.is_set()
        await call.say()  # a few turns later, in a call that went on
        await call.browser.wait_for("reply_done", count=3)
        assert spoke(call, ABUSE_CLOSING)
        await call.session.on_control({"type": "playback_done"})
        assert call.session.ended.is_set()
        assert call.agent.heard == []  # the model never saw either
        assert call.agent.events == ["abuse_warned", "call_ended_for_abuse"]

    scenario_call(steps, stt=["you stupid bot", "shut up you bot"], word_ms=WORD_MS)


def test_abuse_is_counted_across_turns_not_only_back_to_back() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await finish_reply(call, 2)  # the warning
        await call.say()
        await call.browser.wait_for("reply")  # an ordinary turn in between
        await finish_reply(call, 3)
        await call.say()
        await call.browser.wait_for("reply_done", count=4)
        await call.session.on_control({"type": "playback_done"})
        assert call.session.ended.is_set()  # the second abuse, whatever came between
        assert call.agent.heard == ["what are your hours"]

    scenario_call(
        steps,
        stt=["fuck you", "what are your hours", "you're useless"],
        agent=StubAgent("We are open on weekdays."),
    )


def test_a_rude_word_that_is_not_aimed_at_the_assistant_goes_to_the_agent() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply")
        assert call.agent.heard == ["oh shit, I gave the wrong date"]
        assert call.agent.events == []

    scenario_call(
        steps, stt=["oh shit, I gave the wrong date"], agent=StubAgent("No problem, what date?")
    )


def test_an_emergency_in_the_same_utterance_is_answered_and_nothing_else_is_acted_on() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply")
        assert call.agent.heard == ["I can't breathe you stupid bot, bye"]  # the agent answers it
        assert not call.session.ended.is_set()
        assert call.agent.events == []  # no abuse counted, no goodbye

    scenario_call(
        steps,
        stt=["I can't breathe you stupid bot, bye"],
        agent=StubAgent("Please call 911 now."),
    )


# ----- silence (R-178) -----------------------------------------------------------------------
def test_eight_seconds_of_silence_gets_a_reprompt_and_twenty_more_end_the_call() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.sleep.until_waiting(8.0)
        call.sleep.fire()
        await call.browser.wait_for("reply_done", count=2)
        assert spoke(call, REPROMPT)
        assert call.session.state is CallState.SPEAKING
        await call.session.on_control({"type": "playback_done"})
        await call.sleep.until_waiting(20.0)  # the reprompt is not repeated: now the long wait
        call.sleep.fire()
        await call.browser.wait_for("reply_done", count=3)
        assert spoke(call, SILENCE_GOODBYE)
        assert not call.session.ended.is_set()  # not before the goodbye has played
        await call.session.on_control({"type": "playback_done"})
        assert call.session.ended.is_set()
        assert call.agent.events == ["silence_reprompted", "call_ended_for_silence"]
        assert call.agent.heard == []

    scenario_call(steps, word_ms=WORD_MS)


def test_the_patient_speaking_stops_the_silence_clock() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.sleep.until_waiting(8.0)
        await call.say(voiced=1, silent=0)  # the first sound
        await call.browser.wait_for("speech_start")
        await call.sleep.until_waiting()  # not silence any more
        assert call.session.state is CallState.LISTENING

    scenario_call(steps)


def test_a_cough_does_not_end_the_silence_it_starts_the_clock_again_from_zero() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.sleep.until_waiting(8.0)
        await call.say(voiced=1, silent=9)  # 32 ms, under the minimum: a cough
        assert (await call.browser.wait_for("ignored"))["reason"] == "too_short"
        await call.sleep.until_waiting(8.0)  # a new wait, not the old one
        assert len(call.sleep.requested) == 2
        assert call.agent.heard == []

    scenario_call(steps)


def test_speech_the_recogniser_hears_as_nothing_starts_the_clock_again() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("ignored")
        await call.sleep.until_waiting(8.0)

    scenario_call(steps, stt=[""])


def test_after_a_reprompt_a_real_turn_clears_it_so_the_next_silence_is_reprompted_again() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.sleep.until_waiting(8.0)
        call.sleep.fire()
        await finish_reply(call, 2)  # the reprompt
        await call.sleep.until_waiting(20.0)
        await call.say()  # they answer
        await call.browser.wait_for("reply")
        await finish_reply(call, 3)  # the agent's answer
        await call.sleep.until_waiting(8.0)  # the next silence starts again at 8 s, not 20

    scenario_call(steps, stt=["tell me more"], agent=StubAgent("Sure."))


def test_the_silence_clock_never_runs_while_the_assistant_thinks_or_speaks() -> None:
    async def steps(call: Call) -> None:
        agent = call.agent
        assert isinstance(agent, SlowAgent)
        await call.finish_greeting()
        await call.sleep.until_waiting(8.0)
        await call.say()
        await call.browser.wait_for("transcript")
        await eventually(lambda: agent.heard == ["book tuesday"])  # the agent is working on it
        await call.sleep.until_waiting()  # thinking is not silence
        agent.release.set()
        await call.browser.wait_for("reply_done", count=2)
        assert call.session.state is CallState.SPEAKING
        await call.sleep.until_waiting()  # nor is the assistant speaking
        await call.session.on_control({"type": "playback_done"})
        await call.sleep.until_waiting(8.0)  # it starts when the assistant listens

    scenario_call(steps, stt=["book tuesday"], agent=SlowAgent(), word_ms=WORD_MS)


def test_ending_the_call_stops_the_silence_clock() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.sleep.until_waiting(8.0)
        await call.session.end()
        await call.sleep.until_waiting()

    scenario_call(steps)


# ----- an utterance that ran too long (R-179) ------------------------------------------------
def test_an_utterance_cut_at_the_limit_is_not_answered_the_patient_is_asked_to_be_brief() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply_done", count=2)
        assert spoke(call, TOO_LONG)
        assert call.agent.heard == []  # a half-heard monologue is not acted on
        assert call.agent.events == ["utterance_too_long"]
        await call.session.on_control({"type": "playback_done"})
        assert call.session.state is CallState.LISTENING

    scenario_call(steps, stt=["a very long thing"], max_utterance_ms=100, word_ms=WORD_MS)


def test_a_sound_that_turns_out_to_be_a_backchannel_after_the_reply_ended_restarts_the_clock() -> (
    None
):
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await call.say(voiced=4, silent=0)  # speech begins as the reply ends
        await call.browser.wait_for("duck")
        await call.session.on_control({"type": "playback_done"})
        await call.sleep.until_waiting(8.0)
        before = len(call.sleep.requested)
        await call.say(voiced=0, silent=9)  # "mm-hmm" arrives: a false interruption
        await call.browser.wait_for("ignored")
        await call.sleep.until_waiting(8.0)
        assert len(call.sleep.requested) == before + 1  # a fresh wait

    scenario_call(steps, stt=["tell me more", "mm-hmm"], agent=StubAgent(LONG), word_ms=WORD_MS)


def test_a_reply_the_voice_layer_starts_while_the_clock_runs_stops_the_clock() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.sleep.until_waiting(8.0)
        await call.session.say_goodbye_and_hang_up("Goodbye.")
        await call.sleep.until_waiting()  # speaking is not silence, and a goodbye is not repeated

    scenario_call(steps, word_ms=WORD_MS)


# ----- review fixes: thinking, a waiting read-back, emergencies, interruptions, failures -----
def test_abuse_said_while_the_agent_thinks_is_decided_after_its_answer_not_merged() -> None:
    async def steps(call: Call) -> None:
        agent = call.agent
        assert isinstance(agent, SlowAgent)
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("transcript")
        await eventually(lambda: agent.heard == ["book tuesday"])
        await talk_over(call)
        await call.browser.wait_for("transcript", count=2)  # the insult, heard while thinking
        agent.release.set()
        await call.browser.wait_for("reply")
        assert agent.heard == ["book tuesday"]  # the model never saw it
        assert agent.rollbacks == 0  # and the answer to the first turn stands
        await finish_reply(call, 2)
        await call.browser.wait_for("reply_done", count=3)
        assert spoke(call, ABUSE_WARNING)
        assert "abuse_warned" in agent.events

    scenario_call(steps, stt=["book tuesday", "you stupid bot"], agent=SlowAgent(), word_ms=WORD_MS)


def test_a_goodbye_said_while_the_agent_thinks_ends_the_call_after_its_answer() -> None:
    async def steps(call: Call) -> None:
        agent = call.agent
        assert isinstance(agent, SlowAgent)
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("transcript")
        await eventually(lambda: agent.heard == ["book tuesday"])
        await talk_over(call)
        await call.browser.wait_for("transcript", count=2)
        agent.release.set()
        await finish_reply(call, 2)
        await call.browser.wait_for("reply_done", count=3)
        assert spoke(call, GOODBYE)
        await call.session.on_control({"type": "playback_done"})
        assert call.session.ended.is_set()
        assert agent.heard == ["book tuesday"]

    scenario_call(steps, stt=["book tuesday", "bye"], agent=SlowAgent(), word_ms=WORD_MS)


def test_a_second_abuse_said_over_the_first_warning_stops_it_and_ends_the_call() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply_done", count=2)  # the warning, playing
        await talk_over(call)
        await call.browser.wait_for("stop")
        await finish_reply(call, 3)
        assert call.session.ended.is_set()
        assert call.agent.events == ["abuse_warned", "call_ended_for_abuse"]

    scenario_call(steps, stt=["you stupid bot", "shut up you bot"], word_ms=WORD_MS)


def test_the_reprompt_asks_a_waiting_read_back_again_so_a_yes_cannot_commit_the_wrong_thing() -> (
    None
):
    async def steps(call: Call) -> None:
        call.agent.pending = make_pending()
        await call.finish_greeting()
        await call.sleep.until_waiting(8.0)
        call.sleep.fire()
        await call.browser.wait_for("reply_done", count=2)
        spoken = " ".join(m.text for m in synthesized(call)[-3:])
        assert "Shall I go ahead" in spoken  # the read-back, not "are you still there?"
        assert "still there" not in spoken
        assert len(call.agent.restated) == 1  # pending again, and only a fresh yes counts
        assert call.agent.pending is not None
        assert "silence_reprompted" in call.agent.events

    scenario_call(steps, word_ms=WORD_MS)


def test_an_abuse_warning_drops_a_waiting_read_back() -> None:
    async def steps(call: Call) -> None:
        call.agent.pending = make_pending()
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply_done", count=2)
        assert spoke(call, ABUSE_WARNING)
        assert call.agent.pending is None  # a yes to "how can I help?" books nothing
        assert call.agent.events == ["abuse_warned", "read_back_dropped"]

    scenario_call(steps, stt=["you stupid bot"], word_ms=WORD_MS)


def test_asking_for_a_briefer_answer_drops_a_waiting_read_back() -> None:
    async def steps(call: Call) -> None:
        call.agent.pending = make_pending()
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply_done", count=2)
        assert spoke(call, TOO_LONG)
        assert call.agent.pending is None
        assert call.agent.events == ["utterance_too_long", "read_back_dropped"]

    scenario_call(steps, stt=["a very long story"], max_utterance_ms=100, word_ms=WORD_MS)


def test_an_emergency_in_an_utterance_cut_at_the_limit_still_reaches_the_agent() -> None:
    said = "I have been waiting and now I cannot breathe and I have chest pain"

    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("reply")
        assert call.agent.heard == [said]
        assert "utterance_too_long" not in call.agent.events

    scenario_call(steps, stt=[said], max_utterance_ms=100, agent=StubAgent("Call 911 now."))


def test_speaking_over_the_reprompt_is_heard_and_the_next_silence_is_reprompted_again() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.sleep.until_waiting(8.0)
        call.sleep.fire()
        await call.browser.wait_for("reply_done", count=2)  # the reprompt, playing
        await talk_over(call)
        await call.browser.wait_for("reply")
        assert call.agent.heard == ["I need Tuesday"]
        await finish_reply(call, 3)
        await call.sleep.until_waiting(8.0)  # their turn cleared the reprompt

    scenario_call(steps, stt=["I need Tuesday"], agent=StubAgent("Tuesday it is."), word_ms=WORD_MS)


def test_speaking_over_the_silence_goodbye_cancels_the_hang_up() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.sleep.until_waiting(8.0)
        call.sleep.fire()
        await finish_reply(call, 2)  # the reprompt
        await call.sleep.until_waiting(20.0)
        call.sleep.fire()
        await call.browser.wait_for("reply_done", count=3)  # the goodbye, playing
        await talk_over(call)
        await call.browser.wait_for("reply")
        await finish_reply(call, 4)
        assert not call.session.ended.is_set()  # they are here after all
        assert call.session.state is CallState.LISTENING
        await call.sleep.until_waiting(8.0)

    scenario_call(
        steps, stt=["wait one more thing"], agent=StubAgent("Of course."), word_ms=WORD_MS
    )


def test_a_closing_phrase_held_while_the_code_is_offered_again_ends_the_call_after_the_code() -> (
    None
):
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await report(call, 3, 1500, 3000)  # the code is cut off
        await talk_over(call)  # "bye"
        await call.browser.wait_for("reply_done", count=3)  # the offer to say it again
        assert not call.session.ended.is_set()  # the code comes first
        await call.session.on_control({"type": "playback_done"})
        await call.say()  # "yes please"
        await call.browser.wait_for("reply_done", count=4)  # the code, said again
        await report(call, 2, 99_999, 99_999)
        await call.session.on_control({"type": "playback_done"})
        await call.browser.wait_for("reply_done", count=5)  # then the goodbye that was held
        assert spoke(call, GOODBYE)
        await call.session.on_control({"type": "playback_done"})
        assert call.session.ended.is_set()

    scenario_call(
        steps,
        stt=["book it", "okay bye bye now", "yes please"],
        agent=StubAgent(reply_with(CODE_REPLY)),
        word_ms=WORD_MS,
    )


def test_a_goodbye_that_fails_in_synthesis_still_ends_the_call_it_does_not_hang_up_later() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.session.say_goodbye_and_hang_up("please explode")  # the fake engine fails on it
        assert (await call.browser.wait_for("error"))["code"] == "tts_failed"
        await eventually(call.session.ended.is_set)  # decided: the page shows its text
        await call.sleep.until_waiting()

    scenario_call(steps)


def test_recognition_failing_while_listening_starts_the_silence_clock_again() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.sleep.until_waiting(8.0)
        await call.say(voiced=1, silent=0)  # speech begins: the clock stops
        await call.browser.wait_for("speech_start")
        await call.sleep.until_waiting()
        await call.session._on_worker_error(p.WorkerError(code="stt_failed", message="x"))
        await call.sleep.until_waiting(8.0)

    scenario_call(steps)


def test_a_late_transcript_after_the_call_ended_does_nothing() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.session.end()
        late = p.Transcript(turn_id=9, text="hello", audio_ms=500, stt_ms=5)
        await call.session._on_worker(late, b"")
        assert call.session.state is CallState.ENDED
        assert call.agent.heard == []
        await call.sleep.until_waiting()  # and nothing was armed

    scenario_call(steps)


def test_push_to_talk_arms_the_clock_and_a_key_up_with_nothing_heard_starts_it_again() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.session.on_control({"type": "mode", "mode": "ptt"})
        await call.browser.wait_for("mode")
        await call.sleep.until_waiting(8.0)  # armed in this mode too
        await call.session.on_control({"type": "ptt", "state": "down"})
        await call.sleep.until_waiting()  # the key is held: speaking
        await call.say(voiced=0, silent=5)
        await call.session.on_control({"type": "ptt", "state": "up"})
        await call.browser.wait_for("ignored")  # the recogniser heard nothing
        await call.sleep.until_waiting(8.0)

    scenario_call(steps, stt=[""])


def test_abuse_said_while_thinking_is_counted_even_when_the_answer_leaves_a_read_back_waiting() -> (
    None
):
    async def steps(call: Call) -> None:
        agent = call.agent
        assert isinstance(agent, SlowAgent)
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("transcript")
        await eventually(lambda: agent.heard == ["book tuesday"])
        await talk_over(call)
        await call.browser.wait_for("transcript", count=2)
        agent.pending = make_pending()  # the answer being worked on is a read-back
        agent.release.set()
        await finish_reply(call, 2)
        await call.browser.wait_for("reply_done", count=3)
        assert spoke(call, ABUSE_WARNING)
        assert agent.events == ["abuse_warned", "read_back_dropped"]

    scenario_call(steps, stt=["book tuesday", "you stupid bot"], agent=SlowAgent(), word_ms=WORD_MS)


def test_a_late_handler_cannot_bring_an_ended_call_back_to_listening() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.session.end()
        late = p.WorkerError(code="tts_failed", message="x", id=99)
        await call.session._on_worker_error(late)  # a handler that was mid-way when the call ended
        assert call.session.state is CallState.ENDED
        await call.sleep.until_waiting()  # and no clock was started

    scenario_call(steps)


def test_the_clock_does_not_reprompt_a_patient_who_was_still_speaking_as_the_reply_ended() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await call.say(voiced=4, silent=0)  # still talking as the reply ends
        await call.browser.wait_for("duck")
        await call.session.on_control({"type": "playback_done"})
        await call.sleep.until_waiting(8.0)
        call.sleep.fire()  # eight seconds later their words have not arrived
        for _ in range(5):
            await asyncio.sleep(0)  # let the clock task run: it must decide to do nothing
        assert "silence_reprompted" not in call.agent.events
        assert call.session.state is CallState.LISTENING

    scenario_call(steps, stt=["tell me more"], agent=StubAgent(LONG), word_ms=WORD_MS)


class ClockBreaks(StubAgent):
    """An agent whose bookkeeping fails when the silence clock reprompts."""

    def note(self, event: str, **fields: object) -> None:
        if event == "silence_reprompted":
            raise RuntimeError("bookkeeping failed")
        super().note(event, **fields)


def test_a_failure_in_the_silence_clock_ends_the_call_with_a_message_not_a_dead_line() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.sleep.until_waiting(8.0)
        call.sleep.fire()
        error = await call.browser.wait_for("error")
        assert "bookkeeping" not in error["message"]  # the cause is logged by type, not shown
        assert call.session.ended.is_set()

    scenario_call(steps, agent=ClockBreaks())
