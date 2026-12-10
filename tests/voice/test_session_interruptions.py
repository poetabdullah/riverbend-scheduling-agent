"""Every interruption policy of A-43 through the real session and a fake worker that speaks the
real protocol: backchannels, noise and echo resume, a real interruption stops, and what an
interruption means depends on what was playing (R-180, R-194 to R-200). Rows CL-01, CL-20 to CL-39.

The page is simulated by the tests: they report playback progress the way the page does, and the
fake worker says each word for 500 ms so a sentence has a duration to be cut in the middle of.
"""

from __future__ import annotations

import threading
from collections.abc import Callable

from riverbend.agent.state import Pending
from riverbend.voice import protocol as p
from riverbend.voice.session import CallState
from tests.voice.stubs import READ_BACK, StubAgent, make_pending
from tests.voice.test_session import Call, scenario_call

WORD_MS = 500
LONG = "First part here. Second part here. Third part here."  # three sentences of 1500 ms


def reply_with(first: str, then: str = "Okay.") -> Callable[[str], str]:
    """The agent's answer to its first turn, then a short one for each later turn."""
    calls: list[str] = []

    def answer(text: str) -> str:
        calls.append(text)
        return first if len(calls) == 1 else then

    return answer


async def hear_reply(call: Call, said: str = "tell me more") -> None:
    """Greeting done, one patient turn in, and its reply fully synthesized but still playing."""
    await call.finish_greeting()
    await call.say()
    await call.browser.wait_for("reply_done", count=2)
    assert call.session.state is CallState.SPEAKING


async def talk_over(call: Call) -> None:
    """The patient speaks for 128 ms (past the 96 ms confirmation) and then stops."""
    await call.say(voiced=4, silent=9)


def synthesized(call: Call) -> list[p.Synthesize]:
    return [m for m, _ in call.worker.sent if isinstance(m, p.Synthesize)]


async def report(call: Call, count: int, *played_ms: int) -> None:
    """Report playback progress for the first segments of the current reply (the last `count`
    requests sent), as the page does; segments with no entry have played nothing."""
    ids = [m.id for m in synthesized(call)][-count:]
    entries = [{"id": i, "played_ms": ms} for i, ms in zip(ids, played_ms, strict=False)]
    await call.session.on_control({"type": "progress", "segments": entries})


def cancels(call: Call) -> list[p.Cancel]:
    return [m for m, _ in call.worker.sent if isinstance(m, p.Cancel)]


# ----- false interruptions: the reply goes on (R-194) ----------------------------------------
def test_a_backchannel_dips_the_volume_and_it_returns_with_nothing_sent_to_the_agent() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await talk_over(call)
        await call.browser.wait_for("unduck")
        assert call.browser.of_type("duck")
        assert not call.browser.of_type("stop")
        assert not cancels(call)
        assert call.agent.heard == ["tell me more"]
        assert call.session.state is CallState.SPEAKING

    scenario_call(steps, stt=["tell me more", "mm-hmm"], agent=StubAgent(LONG), word_ms=WORD_MS)


def test_okay_yeah_and_right_are_backchannels_too() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        for number in (1, 2, 3):
            await talk_over(call)
            await call.browser.wait_for("unduck", count=number)
        assert not call.browser.of_type("stop")
        assert call.agent.heard == ["tell me more"]

    scenario_call(
        steps,
        stt=["tell me more", "okay", "Yeah.", "right"],
        agent=StubAgent(LONG),
        word_ms=WORD_MS,
    )


def test_noise_the_voice_detector_took_for_speech_restores_the_volume() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await talk_over(call)
        await call.browser.wait_for("unduck")
        assert {"nothing_heard"} == {m["reason"] for m in call.browser.of_type("ignored")}
        assert not call.browser.of_type("stop")

    scenario_call(steps, stt=["tell me more", ""], agent=StubAgent(LONG), word_ms=WORD_MS)


def test_the_assistants_own_voice_in_the_microphone_is_an_echo_and_the_reply_resumes() -> None:
    reply = "I found these openings on Monday. Do any of those work for you?"

    async def steps(call: Call) -> None:
        await hear_reply(call)
        await talk_over(call)
        await call.browser.wait_for("unduck")
        assert [m["reason"] for m in call.browser.of_type("ignored")] == ["echo"]
        assert not call.browser.of_type("stop")
        assert call.agent.heard == ["tell me more"]

    scenario_call(
        steps,
        stt=["tell me more", "found these openings on Monday do any of those work for you"],
        agent=StubAgent(reply),
        word_ms=WORD_MS,
    )


def test_a_cough_shorter_than_the_confirmation_never_lowers_the_volume() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await call.say(voiced=2, silent=9)  # 64 ms of sound
        await call.browser.wait_for("ignored")
        assert not call.browser.of_type("duck")
        assert call.session.state is CallState.SPEAKING

    scenario_call(steps, stt=["tell me more"], agent=StubAgent(LONG), word_ms=WORD_MS)


# ----- a real interruption stops, cancels and trims the history (R-180, R-200) ---------------
def test_a_real_interruption_stops_the_reply_cancels_the_worker_and_trims_the_history() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await report(call, 3, 1500, 600)  # the first sentence in full, the second partly
        await talk_over(call)
        await call.browser.wait_for("duck")
        await call.browser.wait_for("stop")
        await call.browser.wait_for("reply", count=2)
        assert cancels(call) == [p.Cancel()]
        assert call.agent.trimmed == ["First part here."]  # only the sentence heard in full
        assert call.agent.heard == ["tell me more", "wait I need Friday"]
        assert len(call.browser.of_type("reply")) == 2  # one reply per turn, none doubled

    scenario_call(
        steps,
        stt=["tell me more", "wait I need Friday"],
        agent=StubAgent(reply_with(LONG, "Friday it is.")),
        word_ms=WORD_MS,
    )


def test_a_reply_heard_not_at_all_is_trimmed_to_nothing() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await talk_over(call)
        await call.browser.wait_for("stop")
        await call.browser.wait_for("reply", count=2)
        assert call.agent.trimmed == [""]

    scenario_call(
        steps,
        stt=["tell me more", "no please stop it"],
        agent=StubAgent(reply_with(LONG, "Stopped.")),
        word_ms=WORD_MS,
    )


def test_several_interruptions_in_a_row_leave_no_stale_audio_and_no_double_replies() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await talk_over(call)
        await call.browser.wait_for("reply", count=2)
        await call.browser.wait_for("reply_done", count=3)
        await talk_over(call)
        await call.browser.wait_for("reply", count=3)
        await call.browser.wait_for("reply_done", count=4)
        replies = [m["text"] for m in call.browser.of_type("reply")]
        assert replies == [LONG, LONG, LONG]
        assert call.agent.heard == [
            "tell me more",
            "wait one moment please",
            "wait two moments please",
        ]
        sent = [m.id for m in synthesized(call)]
        assert len(sent) == len(set(sent))  # every request id is used once, across interruptions

    scenario_call(
        steps,
        stt=["tell me more", "wait one moment please", "wait two moments please"],
        agent=StubAgent(LONG),
        word_ms=WORD_MS,
    )


# ----- by what was playing: a read-back (R-195) ----------------------------------------------
def read_back_agent(then: str = "Fine.") -> StubAgent:
    agent = StubAgent()
    calls: list[str] = []

    def answer(text: str) -> str:
        calls.append(text)
        if len(calls) == 1:
            agent.pending = make_pending()
            return READ_BACK
        return then

    agent.reply = answer
    return agent


def test_a_yes_over_a_read_back_not_heard_in_full_is_not_consent_it_is_read_back_again() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await report(call, 2, 300)
        await talk_over(call)
        await call.browser.wait_for("stop")
        await call.browser.wait_for("reply_done", count=3)  # the read-back, said again
        assert call.agent.interrupted == 1
        assert len(call.agent.restated) == 1
        assert call.agent.heard == ["book it"]  # the yes never reached the agent as a yes
        again = " ".join(m.text for m in synthesized(call)[-3:])  # three sentences
        assert "let me say that again" in again.casefold()
        assert call.agent.pending is not None  # armed again, to be answered afresh

    scenario_call(
        steps, stt=["book it", "yes yes go ahead"], agent=read_back_agent(), word_ms=WORD_MS
    )


def test_other_words_over_a_read_back_not_heard_in_full_go_to_the_agent_with_nothing_pending() -> (
    None
):
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await report(call, 2, 300)
        await talk_over(call)
        await call.browser.wait_for("reply", count=2)
        assert call.agent.interrupted == 1
        assert call.agent.restated == []
        assert call.agent.pending is None
        assert call.agent.heard == ["book it", "actually make it Tuesday"]

    scenario_call(
        steps, stt=["book it", "actually make it Tuesday"], agent=read_back_agent(), word_ms=WORD_MS
    )


def test_a_read_back_heard_in_full_keeps_its_pending_action_and_a_yes_counts() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await report(call, 2, 4500, 1400)  # every detail, and 70% of the closing question
        await talk_over(call)
        await call.browser.wait_for("reply", count=2)
        assert call.agent.interrupted == 0
        assert call.agent.pending is not None
        assert call.agent.heard == ["book it", "yes please go ahead"]

    scenario_call(
        steps,
        stt=["book it", "yes please go ahead"],
        agent=read_back_agent("Booked."),
        word_ms=WORD_MS,
    )


# ----- by what was playing: a confirmation code (R-196) --------------------------------------
CODE_REPLY = "Booked for Wednesday. Your code is SGPMHB10. Anything else?"


def test_a_code_cut_off_is_never_delivered_it_is_offered_again_and_said_on_a_yes() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await report(call, 3, 1500, 3000)  # the code sentence is cut part-way
        await talk_over(call)
        await call.browser.wait_for("stop")
        await call.browser.wait_for("reply_done", count=3)
        assert "cut off" in " ".join(m.text for m in synthesized(call)[-2:])
        assert call.agent.heard == ["book it"]  # the interruption waits for the answer
        await call.session.on_control({"type": "playback_done"})
        await call.say()
        await call.browser.wait_for("reply_done", count=4)
        spoken = " ".join(m.text for m in synthesized(call)[-3:])
        assert "confirmation code again" in spoken
        assert "S as in Sierra" in spoken
        await report(call, 2, 99_999, 99_999)  # the repeat plays to its end
        await call.session.on_control({"type": "playback_done"})
        await call.session.end()
        assert "code_not_delivered" not in call.agent.events

    scenario_call(
        steps,
        stt=["book it", "thanks that is great", "yes please"],
        agent=StubAgent(reply_with(CODE_REPLY)),
        word_ms=WORD_MS,
    )


def test_a_code_never_delivered_is_recorded_when_the_call_ends() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await talk_over(call)
        await call.browser.wait_for("reply_done", count=3)
        await call.session.on_control({"type": "playback_done"})
        await call.say()  # "no thanks": not a yes, so the code is not repeated
        await call.browser.wait_for("reply", count=2)
        await call.session.end()
        assert call.agent.events.count("code_not_delivered") == 1
        assert call.agent.heard == ["book it", "thanks that is great no thanks"]  # words, merged

    scenario_call(
        steps,
        stt=["book it", "thanks that is great", "no thanks"],
        agent=StubAgent(reply_with(CODE_REPLY, "You're welcome.")),
        word_ms=WORD_MS,
    )


def test_a_patient_who_asks_to_hear_the_code_again_gets_it_at_once() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await talk_over(call)
        await call.browser.wait_for("reply_done", count=3)
        spoken = " ".join(m.text for m in synthesized(call)[-3:])
        assert "confirmation code again" in spoken
        assert "cut off" not in spoken
        assert call.agent.heard == ["book it"]

    scenario_call(
        steps,
        stt=["book it", "can you say that again"],
        agent=StubAgent(reply_with(CODE_REPLY)),
        word_ms=WORD_MS,
    )


# ----- an emergency message is never cut, and is said again (R-198) --------------------------
def test_an_emergency_message_is_never_cut_and_is_said_once_more_if_talked_over() -> None:
    async def steps(call: Call) -> None:
        agent = call.agent
        await call.finish_greeting()
        agent.safety = True
        await call.say()
        await call.browser.wait_for("reply_done", count=2)
        await talk_over(call)
        await call.browser.wait_for("ignored")  # nothing was ducked, stopped or cancelled
        assert not call.browser.of_type("duck")
        assert not call.browser.of_type("stop")
        assert not cancels(call)
        assert agent.heard == ["help"]
        await call.session.on_control({"type": "playback_done"})  # the message ends
        await call.browser.wait_for("reply_done", count=3)
        assert (
            "let me say that again" in " ".join(m.text for m in synthesized(call)[-2:]).casefold()
        )
        await talk_over(call)  # talking over the repeat does not make a third
        await call.session.on_control({"type": "playback_done"})
        await call.browser.wait_for("state", count=6)
        assert call.session.state is CallState.LISTENING
        assert len([m for m in synthesized(call) if "emergency" in m.text]) == 2

    scenario_call(
        steps,
        stt=["help", "what", "wait"],
        agent=StubAgent("If this is an emergency, call 911 now."),
        word_ms=WORD_MS,
    )


# ----- a goodbye (R-199) ---------------------------------------------------------------------
def test_a_goodbye_that_is_not_interrupted_ends_the_call_after_it_has_played() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.session.say_goodbye_and_hang_up("Goodbye and take care.")
        await call.browser.wait_for("reply_done", count=2)
        assert not call.session.ended.is_set()  # not until the audio has played
        await call.session.on_control({"type": "playback_done"})
        assert call.session.ended.is_set()

    scenario_call(steps, word_ms=WORD_MS)


def test_a_goodbye_that_is_interrupted_cancels_the_hang_up_and_the_call_goes_on() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.session.say_goodbye_and_hang_up("Goodbye and take care.")
        await call.browser.wait_for("reply_done", count=2)
        await talk_over(call)
        await call.browser.wait_for("reply", count=1)
        await call.browser.wait_for("reply_done", count=3)
        await call.session.on_control({"type": "playback_done"})
        assert not call.session.ended.is_set()
        assert call.agent.heard == ["wait one more thing"]
        assert call.session.state is CallState.LISTENING

    scenario_call(
        steps,
        stt=["wait one more thing"],
        agent=StubAgent("Of course, what is it?"),
        word_ms=WORD_MS,
    )


# ----- speech while the agent is thinking (R-197) --------------------------------------------
class SlowAgent(StubAgent):
    """Its first turn waits until released; `commit` makes that turn a committed change."""

    def __init__(self, *, commit: bool = False) -> None:
        super().__init__()
        self.release = threading.Event()
        self.commit = commit
        self.pending_after_commit: Pending | None = None
        self._first = True

    def handle(self, text: str) -> str:
        self.heard.append(text)
        if self._first:
            self._first = False
            assert self.release.wait(10)
            if self.commit:
                self.commits += 1
                self.pending = self.pending_after_commit
            return "Booked it for Tuesday." if self.commit else "Tuesday, then."
        return "Friday, then."


def test_speech_while_thinking_cancels_the_turn_and_merges_both_utterances_into_one() -> None:
    async def steps(call: Call) -> None:
        agent = call.agent
        assert isinstance(agent, SlowAgent)
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("transcript")
        await talk_over(call)
        await call.browser.wait_for("transcript", count=2)  # heard while the agent still thinks
        agent.release.set()
        await call.browser.wait_for("reply")
        assert agent.heard == ["book tuesday", "book tuesday actually Friday"]
        assert agent.rollbacks == 1
        assert "turn_merged" in agent.events
        await call.browser.wait_for("reply_done", count=2)
        assert [m["text"] for m in call.browser.of_type("reply")] == ["Friday, then."]  # one reply

    scenario_call(
        steps, stt=["book tuesday", "actually Friday"], agent=SlowAgent(), word_ms=WORD_MS
    )


def test_speech_while_a_commit_runs_lets_it_finish_tells_the_result_and_answers_after() -> None:
    async def steps(call: Call) -> None:
        agent = call.agent
        assert isinstance(agent, SlowAgent)
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("transcript")
        await talk_over(call)
        await call.browser.wait_for("transcript", count=2)
        agent.release.set()
        reply = await call.browser.wait_for("reply")
        assert reply["text"].startswith("Booked it for Tuesday.")
        assert reply["text"].endswith("If you want to change that, just tell me.")
        assert agent.rollbacks == 0  # the commit stands
        await call.browser.wait_for("reply_done", count=2)
        await call.session.on_control({"type": "playback_done"})
        await call.browser.wait_for("reply", count=2)
        assert agent.heard == ["book tuesday", "actually Friday"]  # answered as the next turn

    scenario_call(
        steps,
        stt=["book tuesday", "actually Friday"],
        agent=SlowAgent(commit=True),
        word_ms=WORD_MS,
    )


def test_a_backchannel_while_the_agent_thinks_does_not_cancel_the_turn() -> None:
    async def steps(call: Call) -> None:
        agent = call.agent
        assert isinstance(agent, SlowAgent)
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("transcript")
        await talk_over(call)
        await call.browser.wait_for("ignored")  # the backchannel was heard and set aside
        agent.release.set()
        await call.browser.wait_for("reply")
        assert agent.heard == ["book tuesday"]
        assert agent.rollbacks == 0
        assert call.browser.of_type("ignored")[0]["reason"] == "backchannel"

    scenario_call(steps, stt=["book tuesday", "mm-hmm"], agent=SlowAgent(), word_ms=WORD_MS)


# ----- push to talk is an interruption too, and the echo after a reply -----------------------
def test_holding_the_talk_key_over_a_reply_lowers_the_volume_and_a_backchannel_restores_it() -> (
    None
):
    async def hold(call: Call) -> None:
        await call.session.on_control({"type": "ptt", "state": "down"})
        await call.say(voiced=4, silent=0)
        await call.session.on_control({"type": "ptt", "state": "up"})

    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.session.on_control({"type": "mode", "mode": "ptt"})
        await call.browser.wait_for("mode")
        await hold(call)  # a turn: the agent answers
        await call.browser.wait_for("reply_done", count=2)
        assert call.session.state is CallState.SPEAKING
        await hold(call)  # the key held over the reply, then a backchannel
        await call.browser.wait_for("duck")
        await call.browser.wait_for("unduck")
        assert not call.browser.of_type("stop")

    scenario_call(steps, stt=["tell me more", "mm-hmm"], agent=StubAgent(LONG), word_ms=WORD_MS)


def test_a_transcript_that_is_the_tail_of_the_reply_just_played_is_ignored() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await call.session.on_control({"type": "playback_done"})
        await call.say()  # the reply's own last words, heard after it ended
        await call.browser.wait_for("ignored")
        assert call.agent.heard == ["tell me more"]
        assert call.browser.of_type("ignored")[-1]["reason"] == "echo"

    scenario_call(
        steps,
        stt=["tell me more", "first part here second part here"],
        agent=StubAgent(LONG),
        word_ms=WORD_MS,
    )


def test_a_malformed_progress_report_is_ignored() -> None:
    async def steps(call: Call) -> None:
        await call.finish_greeting()
        await call.session.on_control({"type": "progress", "segments": "nonsense"})
        await call.session.on_control(
            {"type": "progress", "segments": [{"id": 1}, 7, None, {"id": "x", "played_ms": 5}]}
        )
        assert call.session.state is CallState.LISTENING

    scenario_call(steps)


# ----- review findings: volume, held words, history, hang-up, frozen playback, echo ----------
def test_a_duck_near_the_end_of_a_reply_is_undone_when_the_reply_ends_not_left_for_the_next() -> (
    None
):
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await call.say(voiced=4, silent=0)  # speech begins, the transcript is not here yet
        await call.browser.wait_for("duck")
        await call.session.on_control({"type": "playback_done"})  # the reply ends first
        assert call.browser.of_type("unduck")  # so the next reply does not start quietly
        await call.say(voiced=0, silent=9)  # now the words arrive, to a call that is listening
        await call.browser.wait_for("ignored")
        assert call.browser.of_type("ignored")[-1]["reason"] == "backchannel"
        assert call.agent.heard == ["tell me more"]

    scenario_call(steps, stt=["tell me more", "mm-hmm"], agent=StubAgent(LONG), word_ms=WORD_MS)


def test_words_held_over_a_commit_join_the_next_interruption_and_are_not_answered_twice() -> None:
    async def steps(call: Call) -> None:
        agent = call.agent
        assert isinstance(agent, SlowAgent)
        await call.finish_greeting()
        await call.say()
        await call.browser.wait_for("transcript")
        await talk_over(call)
        await call.browser.wait_for("transcript", count=2)
        agent.release.set()
        await call.browser.wait_for(
            "reply_done", count=2
        )  # the result, with "actually Friday" held
        await talk_over(call)  # the patient interrupts the result
        await call.browser.wait_for("reply", count=2)
        assert agent.heard == ["book tuesday", "actually Friday also cancel monday"]
        await call.browser.wait_for("reply_done", count=3)
        await call.session.on_control({"type": "playback_done"})
        assert agent.heard.count("actually Friday") == 0  # never replayed as a turn of its own
        assert call.session.state is CallState.LISTENING

    scenario_call(
        steps,
        stt=["book tuesday", "actually Friday", "also cancel monday"],
        agent=SlowAgent(commit=True),
        word_ms=WORD_MS,
    )


def test_held_words_are_not_replayed_over_a_read_back_that_waits_for_its_own_yes() -> None:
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
        assert agent.heard == ["book tuesday"]  # "yeah yes" is not this read-back's answer
        assert "held_text_dropped" in agent.events
        assert call.session.state is CallState.LISTENING

    slow = SlowAgent(commit=True)
    slow.pending_after_commit = make_pending()
    scenario_call(steps, stt=["book tuesday", "yeah yes"], agent=slow, word_ms=WORD_MS)


def test_a_line_the_voice_layer_says_itself_is_never_trimmed_into_the_agents_history() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await report(call, 3, 1500, 3000)
        await talk_over(call)  # the code is cut: trims the agent's reply, once
        await call.browser.wait_for("reply_done", count=3)  # the offer to say it again
        await talk_over(call)  # and the patient talks over the offer
        await call.browser.wait_for("reply", count=2)
        assert len(call.agent.trimmed) == 1  # the offer was never in the agent's history
        assert (
            call.agent.heard[-1] == "thanks that is great what about tuesday"
        )  # their earlier words kept

    scenario_call(
        steps,
        stt=["book it", "thanks that is great", "what about tuesday"],
        agent=StubAgent(reply_with(CODE_REPLY, "Tuesday is open.")),
        word_ms=WORD_MS,
    )


def test_hanging_up_while_the_code_is_still_playing_records_that_it_was_not_delivered() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await report(call, 3, 1500, 700)  # the patient leaves in the middle of the code
        await call.session.end()
        assert call.agent.events.count("code_not_delivered") == 1

    scenario_call(steps, stt=["book it"], agent=StubAgent(reply_with(CODE_REPLY)), word_ms=WORD_MS)


def test_audio_played_after_the_patient_began_to_speak_does_not_make_a_read_back_heard() -> None:
    async def steps(call: Call) -> None:
        await hear_reply(call)
        await report(call, 2, 300)  # the patient starts to speak 300 ms in
        await call.say(voiced=4, silent=0)
        await call.browser.wait_for("duck")
        await report(call, 2, 400)  # the page's next report: the position at the duck
        await report(call, 2, 4500, 3000)  # the rest plays on, quietly, under their voice
        await call.say(voiced=0, silent=9)
        await call.browser.wait_for("reply_done", count=3)  # said again: it was not heard
        assert len(call.agent.restated) == 1
        assert call.agent.heard == ["book it"]

    scenario_call(
        steps, stt=["book it", "yes yes go ahead"], agent=read_back_agent(), word_ms=WORD_MS
    )


def test_a_patient_quoting_an_option_just_offered_is_a_turn_not_an_echo() -> None:
    offer = "I can do Wednesday at one o'clock. Does that suit you?"

    async def steps(call: Call) -> None:
        await hear_reply(call)
        await call.session.on_control({"type": "playback_done"})
        await call.say()  # "Wednesday at one o'clock", seconds after the offer
        await call.browser.wait_for("reply", count=2)
        assert call.agent.heard == ["tell me more", "Wednesday at one o'clock"]
        assert not [m for m in call.browser.of_type("ignored") if m["reason"] == "echo"]

    scenario_call(
        steps,
        stt=["tell me more", "Wednesday at one o'clock"],
        agent=StubAgent(reply_with(offer, "Booked.")),
        word_ms=WORD_MS,
    )


def test_the_echo_window_closes_two_seconds_after_the_reply_ends() -> None:
    echo = "first part here second part here third part here"

    def run(seconds_after: float) -> StubAgent:
        now = [0.0]

        async def steps(call: Call) -> None:
            await hear_reply(call)
            now[0] = 100.0
            await call.session.on_control({"type": "playback_done"})  # ends at t = 100
            now[0] = 100.0 + seconds_after
            await call.say()
            if seconds_after < 2.0:
                await call.browser.wait_for("ignored")
            else:
                await call.browser.wait_for("reply", count=2)

        call = scenario_call(
            steps,
            stt=["tell me more", echo],
            agent=StubAgent(LONG),
            word_ms=WORD_MS,
            clock=lambda: now[0],
        )
        assert isinstance(call.agent, StubAgent)
        return call.agent

    assert run(1.9).heard == ["tell me more"]  # still the tail of the reply: ignored
    assert run(2.1).heard == ["tell me more", echo]  # after the window: the patient's words
