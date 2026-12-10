"""A misheard name is corrected before anything is booked (row BK-19, R-28, R-31).

By voice a name can be heard wrongly. The read-back says it, the patient says "no, it's spelled
...", and nothing may be booked until the corrected name has been read back and a yes follows it.
"""

from __future__ import annotations

from collections.abc import Callable

from riverbend.agent.model import call, say
from tests.agent.conftest import Rig
from tests.agent.test_agent_guarantees import PREPARE, commit

MakeRig = Callable[..., Rig]
HEARD_WRONG = call(
    "prepare_booking", type="follow-up", slot="s1", name="Alex Doo", date_of_birth="1990-01-02"
)
FIND = call("find_slots", type="follow-up", when="tomorrow", next_range=False)


def test_a_misheard_name_is_corrected_by_spelling_it_and_only_the_corrected_name_is_booked(
    make_rig: MakeRig,
) -> None:
    rig = make_rig(
        [
            FIND,
            HEARD_WRONG,
            say("Book tomorrow at nine for Alex Doo, born 2 January 1990. Shall I go ahead?"),
            PREPARE,  # the corrected name
            say("Book tomorrow at nine for Alex Doe, born 2 January 1990. Shall I go ahead?"),
            commit,
            say("Booked."),
        ]
    )
    rig.agent.handle("a follow-up tomorrow for Alex Doo, born 2 January 1990")
    wrong = rig.agent.state.pending
    assert wrong is not None
    assert wrong.body is not None
    assert wrong.body["name"] == "Alex Doo"

    rig.agent.handle("no, it's spelled D O E")  # not a yes, so nothing can commit on it
    corrected = rig.agent.state.pending
    assert corrected is not None
    assert corrected.body is not None
    assert corrected.body["name"] == "Alex Doe"
    assert corrected.payload_hash != wrong.payload_hash
    assert not rig.agent.state.commit_allowed  # the corrected read-back still needs its own yes

    rig.agent.handle("yes")
    assert rig.last_tool_result()["done"] is True
    booked = rig.http.post(
        "/appointment-lookup",
        json={"code": rig.last_tool_result()["confirmation_code"].replace("-", "")},
        headers={"X-Session-Id": "peek-session-9999"},
    )
    assert booked.status_code == 200  # the appointment exists, under the corrected name's record


def test_a_no_with_a_spelling_never_commits_the_misheard_booking(make_rig: MakeRig) -> None:
    rig = make_rig(
        [
            FIND,
            HEARD_WRONG,
            say("Book tomorrow at nine for Alex Doo, born 2 January 1990. Shall I go ahead?"),
            say("Sorry about that. Could you spell the name for me?"),
        ]
    )
    rig.agent.handle("a follow-up tomorrow for Alex Doo, born 2 January 1990")
    rig.agent.handle("no, it's spelled D O E")
    assert rig.agent.state.pending is None  # the wrong booking was dropped
    assert not any(
        block.get("name") == "commit_pending"
        for request in rig.model.requests
        for message in request["messages"]
        if isinstance(message["content"], list)
        for block in message["content"]
        if isinstance(block, dict)
    )
