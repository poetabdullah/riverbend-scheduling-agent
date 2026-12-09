"""What the agent core offers the voice layer when a patient talks over it (A-43, R-195..R-200)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from riverbend.agent.model import ModelReply, call, say
from tests.agent.conftest import Rig
from tests.agent.test_agent_guarantees import PREPARE, commit

MakeRig = Callable[..., Rig]
Step = ModelReply | Callable[[list[dict[str, Any]]], ModelReply]
OPEN = "a follow-up tomorrow for Alex Doe, born 2 January 1990"


def booking_script(*after: Step) -> list[Step]:
    find = call("find_slots", type="follow-up", when="tomorrow", next_range=False)
    return [find, PREPARE, say("Book tomorrow at nine. Shall I go ahead?"), *after]


def test_interrupt_returns_the_dropped_action_with_its_read_back(make_rig: MakeRig) -> None:
    rig = make_rig(booking_script())
    rig.agent.handle(OPEN)
    pending = rig.agent.interrupt()
    assert pending is not None
    assert pending.action == "booking"
    assert pending.read_back
    assert rig.agent.state.pending is None
    assert rig.agent.interrupt() is None  # nothing pending: nothing to return


def test_a_restated_read_back_needs_a_fresh_yes_in_a_later_turn(make_rig: MakeRig) -> None:
    rig = make_rig(booking_script(commit, say("Booked.")))
    rig.agent.handle(OPEN)
    pending = rig.agent.interrupt()
    assert pending is not None
    rig.agent.restate(pending)
    assert rig.agent.state.pending is not None
    assert not rig.agent.state.commit_allowed  # restating is not consent
    rig.agent.handle("yes")
    assert rig.last_tool_result()["done"] is True


def test_a_restated_read_back_is_dropped_by_anything_but_a_clear_yes(make_rig: MakeRig) -> None:
    rig = make_rig(booking_script(say("Of course, what would you like to change?")))
    rig.agent.handle(OPEN)
    pending = rig.agent.interrupt()
    assert pending is not None
    rig.agent.restate(pending)
    rig.agent.handle("actually make it two pm")
    assert rig.agent.state.pending is None


def test_restating_keeps_the_original_expiry_and_records_an_event(make_rig: MakeRig) -> None:
    rig = make_rig(booking_script())
    rig.agent.handle(OPEN)
    pending = rig.agent.interrupt()
    assert pending is not None
    rig.clock.advance(minutes=1)
    rig.agent.restate(pending)
    assert rig.agent.state.pending is not None
    assert rig.agent.state.pending.expires_at == pending.expires_at
    assert "read_back_repeated" in rig.agent.events.names()


def test_a_checkpoint_returns_the_conversation_to_before_a_turn(make_rig: MakeRig) -> None:
    rig = make_rig(booking_script(say("Fine.")))
    saved = rig.agent.checkpoint()
    rig.agent.handle(OPEN)
    assert rig.agent.state.pending is not None
    rig.agent.rollback(saved)
    assert rig.agent.state.pending is None
    assert rig.agent.state.turn == saved.state.turn
    assert rig.agent.checkpoint().history == []


def test_a_checkpoint_taken_mid_conversation_keeps_what_came_before(make_rig: MakeRig) -> None:
    rig = make_rig([say("Hello."), say("Second."), say("Third.")])
    rig.agent.handle("hi")
    saved = rig.agent.checkpoint()
    rig.agent.handle("and then")
    rig.agent.rollback(saved)
    assert rig.agent.state.turn == 1
    assert len(rig.agent.checkpoint().history) == 1
    assert rig.agent.handle("again") == "Third."  # the script moved on; the history did not


def test_the_history_keeps_only_the_part_of_a_reply_the_patient_heard(make_rig: MakeRig) -> None:
    rig = make_rig([say("First sentence. Second sentence. Third sentence."), say("Ok.")])
    rig.agent.handle("hi")
    rig.agent.trim_last_reply("First sentence.")
    rig.agent.handle("go on")
    earlier = rig.model.requests[-1]["messages"][1]
    assert earlier["role"] == "assistant"
    assert "First sentence." in earlier["content"]
    assert "Second sentence" not in str(earlier["content"])
    assert "interrupted" in earlier["content"]
    assert "reply_interrupted" in rig.agent.events.names()


def test_a_reply_heard_not_at_all_is_marked_as_such_in_the_history(make_rig: MakeRig) -> None:
    rig = make_rig([say("A long answer the patient cut off at once."), say("Ok.")])
    rig.agent.handle("hi")
    rig.agent.trim_last_reply("")
    rig.agent.handle("sorry")
    earlier = rig.model.requests[-1]["messages"][1]
    assert "before hearing" in earlier["content"]
    assert "long answer" not in earlier["content"]


def test_trimming_with_no_history_is_harmless(make_rig: MakeRig) -> None:
    rig = make_rig([])
    rig.agent.trim_last_reply("anything")


def test_a_safety_reply_is_flagged_and_an_ordinary_one_is_not(make_rig: MakeRig) -> None:
    rig = make_rig([say("How can I help?")])
    rig.agent.handle("I have chest pain and cannot breathe")
    assert rig.agent.last_reply_was_safety
    rig.agent.handle("book me a visit")
    assert not rig.agent.last_reply_was_safety
