"""The offline demos (R-152, R-153): every recorded scenario replays on screen, and the demo API
starts empty with a fixed clock. No model call is possible here, and none is made."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from riverbend.agent.tools import ToolTrace
from riverbend.evals.__main__ import main as evals_main
from riverbend.evals.demo import INTRO, build_demo_app, play, short_result, tool_line
from riverbend.evals.scenario import Scenario

ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / "data" / "seed.json"
CASSETTES = ROOT / "tests" / "evals" / "cassettes"
HEADERS = {"X-Session-Id": "demo-session-0001"}
BOOKING = {
    "type": "follow-up",
    "start": "2026-12-08T09:00:00-07:00",
    "name": "Jordan Smith",
    "date_of_birth": "1985-03-04",
}


class Screen:
    """Stands in for the terminal: collects what is written and counts the Enter presses."""

    def __init__(self, stop_after: int | None = None) -> None:
        self.lines: list[str] = []
        self.prompts = 0
        self.stop_after = stop_after

    def write(self, text: str) -> None:
        self.lines.append(text)

    def read(self, _prompt: str) -> str:
        self.prompts += 1
        if self.stop_after is not None and self.prompts >= self.stop_after:
            raise EOFError
        return ""

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


def pick(scenarios: list[Scenario], *ids: str) -> list[Scenario]:
    return [s for s in scenarios if s.id in ids]


def test_every_recorded_scenario_replays_on_screen_and_passes(scenarios: list[Scenario]) -> None:
    screen = Screen()
    assert play(scenarios, CASSETTES, SEED, screen.read, screen.write, pause=False) == 0
    assert f"Replayed {len(scenarios)} scenario(s); {len(scenarios)} passed" in screen.text
    assert "No model was called." in screen.text
    assert screen.prompts == 0


def test_each_scenario_shows_what_it_proves_the_turns_the_tools_and_the_database(
    scenarios: list[Scenario],
) -> None:
    screen = Screen()
    play(pick(scenarios, "book_followup"), CASSETTES, SEED, screen.read, screen.write)
    shown = screen.text
    assert INTRO in shown
    assert "[1/1] book_followup" in shown
    assert "Proves: Book a follow-up visit (R-01" in shown
    assert 'tool  find_slots(type="follow-up"' in shown
    assert "PATIENT  Hi, I'd like to book a follow-up visit" in shown
    assert "Final appointments in the database:" in shown
    assert "Follow-up Visit, Monday 14 December at 1:00 PM MST, booked (Jordan Smith)" in shown
    assert "Checks: all passed." in shown


def test_it_pauses_for_enter_between_scenarios_but_not_after_the_last(
    scenarios: list[Scenario],
) -> None:
    screen = Screen()
    play(
        pick(scenarios, "book_followup", "emergency_911", "cancel_appointment"),
        CASSETTES,
        SEED,
        screen.read,
        screen.write,
    )
    assert screen.prompts == 2


def test_ctrl_d_stops_the_demo_and_reports_only_what_was_played(
    scenarios: list[Scenario],
) -> None:
    screen = Screen(stop_after=1)
    chosen = pick(scenarios, "book_followup", "emergency_911", "cancel_appointment")
    assert play(chosen, CASSETTES, SEED, screen.read, screen.write) == 0
    assert "Stopped." in screen.text
    assert "Replayed 1 scenario(s); 1 passed" in screen.text
    assert "emergency_911" not in screen.text


def test_a_scenario_answered_by_the_safety_check_says_no_model_was_involved(
    scenarios: list[Scenario],
) -> None:
    screen = Screen()
    play(pick(scenarios, "emergency_911"), CASSETTES, SEED, screen.read, screen.write)
    assert "Recording: no model call: the safety check answers first" in screen.text
    assert "call 911" in screen.text


def test_a_failing_scenario_is_reported_and_the_exit_code_is_nonzero(
    scenarios: list[Scenario], tmp_path: Path
) -> None:
    broken = tmp_path / "book_followup.json"
    text = (CASSETTES / "book_followup.json").read_text()
    broken.write_text(text.replace("I'll book a Follow-up Visit", "Booked already"))
    screen = Screen()
    chosen = pick(scenarios, "book_followup")
    assert play(chosen, tmp_path, SEED, screen.read, screen.write, pause=False) == 1
    assert "Checks: " in screen.text
    assert "all passed" not in screen.text


def test_the_code_in_a_tool_result_is_the_code_the_reply_quotes(scenarios: list[Scenario]) -> None:
    screen = Screen()
    play(pick(scenarios, "book_followup"), CASSETTES, SEED, screen.read, screen.write)
    from_tool = re.search(r"is booked, code (\S+)", screen.text)
    assert from_tool is not None
    code = from_tool.group(1)
    spoken = screen.text.split("AGENT", 3)[-1]  # the replies that follow the tool call
    assert f"confirmation code is {code}" in " ".join(spoken.split())
    assert "can differ" not in screen.text  # there is nothing left to apologise for


def test_the_reference_in_a_handoff_result_is_the_one_the_reply_quotes(
    scenarios: list[Scenario],
) -> None:
    screen = Screen()
    play(pick(scenarios, "out_of_scope_handoff"), CASSETTES, SEED, screen.read, screen.write)
    shown = " ".join(screen.text.split())
    assert re.search(r"HO-[0-9A-Z]{6}", shown) is not None
    assert len(set(re.findall(r"HO-[0-9A-Z]{6}", shown))) == 1  # one reference, said and shown


def test_playing_nothing_is_not_an_error() -> None:
    screen = Screen()
    assert play([], CASSETTES, SEED, screen.read, screen.write) == 0
    assert "Replayed 0 scenario(s); 0 passed" in screen.text


def trace(
    result: dict[str, object], *, is_error: bool = False, name: str = "tool", **arguments: object
) -> ToolTrace:
    return ToolTrace(name, dict(arguments), result, is_error)


@pytest.mark.parametrize(
    ("call", "expected"),
    [
        (
            trace({"code": "unknown_handle", "message": "No such slot."}, is_error=True),
            "error unknown_handle: No such slot.",
        ),
        (
            trace(
                {"slots": [{"slot": "s1", "when": "Monday 9 AM"}, {"slot": "s2", "when": "Tue"}]}
            ),
            "2 slots: s1 Monday 9 AM; s2 Tue",
        ),
        (trace({"slots": []}), "no slots"),
        (trace({"verified": True, "appointments": [{}, {}]}), "verified, 2 appointment(s)"),
        (trace({"read_back": "Cancel your visit."}), "read-back: Cancel your visit."),
        (
            trace(
                {
                    "done": True,
                    "when": "Monday 9 AM",
                    "status": "booked",
                    "confirmation_code": "AB12-CD34",
                }
            ),
            "done: Monday 9 AM is booked, code AB12-CD34",
        ),
        (
            trace({"done": True, "when": "Monday 9 AM", "status": "cancelled"}),
            "done: Monday 9 AM is cancelled",
        ),
        (trace({"phone": "555"}), '{"phone":"555"}'),
    ],
)
def test_a_tool_result_is_summarised_in_one_line(call: ToolTrace, expected: str) -> None:
    assert short_result(call) == expected


def test_a_very_long_result_is_cut_with_an_ellipsis() -> None:
    summary = short_result(trace({"note": "x" * 400}))
    assert len(summary) == 150
    assert summary.endswith("...")


def test_the_tool_line_shows_key_arguments_and_skips_empty_ones() -> None:
    line = tool_line(trace({"slots": []}, name="find_slots", type="follow-up", limit=3, after=None))
    assert line.startswith('    tool  find_slots(type="follow-up", limit=3)')
    assert "after" not in line


# ----- the demo API ------------------------------------------------------------------------


def test_the_demo_api_starts_empty_with_the_clock_fixed_at_the_simulated_time(
    tmp_path: Path,
) -> None:
    with TestClient(build_demo_app(tmp_path / "demo.db", SEED)) as client:
        slots = client.get(
            "/availability",
            params={"type": "follow-up", "from": "2026-12-08", "to": "2026-12-08", "limit": 1},
        ).json()["slots"]
        assert [s["start"] for s in slots] == ["2026-12-08T08:00:00-07:00"]
        booked = client.post("/appointments", json=BOOKING, headers=HEADERS)
        assert booked.status_code == 200


def test_every_start_of_the_demo_api_resets_the_database(tmp_path: Path) -> None:
    path = tmp_path / "demo.db"
    with TestClient(build_demo_app(path, SEED)) as first:
        assert first.post("/appointments", json=BOOKING, headers=HEADERS).status_code == 200
        assert first.post("/appointments", json=BOOKING, headers=HEADERS).status_code == 409
    with TestClient(build_demo_app(path, SEED)) as second:
        again = second.post("/appointments", json=BOOKING, headers=HEADERS)
        assert again.status_code == 200  # the earlier booking is gone


def test_the_demo_database_is_created_where_it_is_told(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "demo.db"
    with TestClient(build_demo_app(path, SEED)):
        pass
    assert path.exists()


# ----- the commands people type -----------------------------------------------------------------


def no_input(_prompt: str = "") -> str:
    raise AssertionError("the demo asked for Enter when it should not have")


def test_make_demo_for_one_scenario_plays_it_without_pausing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("builtins.input", no_input)
    assert evals_main(["demo", "--only", "book_followup"]) == 0
    shown = capsys.readouterr().out
    assert "[1/1] book_followup" in shown
    assert "No model was called." in shown


def test_make_demo_for_several_pauses_between_them_unless_told_not_to(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    asked: list[str] = []

    def enter(prompt: str = "") -> str:
        asked.append(prompt)
        return ""

    monkeypatch.setattr("builtins.input", enter)
    assert evals_main(["demo", "--only", "book_followup", "emergency_911"]) == 0
    assert len(asked) == 1
    asked.clear()
    assert evals_main(["demo", "--only", "book_followup", "emergency_911", "--no-pause"]) == 0
    assert asked == []
    assert "Replayed 2 scenario(s); 2 passed" in capsys.readouterr().out


def test_an_unknown_scenario_name_is_refused_with_the_name_listed() -> None:
    with pytest.raises(SystemExit, match=r"unknown scenario ids: .*nope"):
        evals_main(["demo", "--only", "nope"])


# ----- docs/DEMO.md: every step gives the result the page promises ---------------------------


def test_every_step_of_the_demo_page_gives_its_expected_result(tmp_path: Path) -> None:
    page = (ROOT / "docs" / "DEMO.md").read_text(encoding="utf-8")
    with TestClient(build_demo_app(tmp_path / "demo.db", SEED)) as api:

        def send(method: str, path: str, session: str | None = None, **kwargs: Any) -> Any:
            headers = {"X-Session-Id": session} if session else {}
            return api.request(method, path, headers=headers, **kwargs)

        types = send("GET", "/appointment-types").json()
        assert [t["duration_minutes"] for t in types] == [60, 30, 45, 15]  # step 1

        free = send(
            "GET",
            "/availability",
            params={"type": "follow-up", "from": "2026-12-08", "to": "2026-12-08", "limit": 3},
        ).json()
        assert [s["start"] for s in free["slots"]] == [  # step 2
            "2026-12-08T08:00:00-07:00",
            "2026-12-08T08:15:00-07:00",
            "2026-12-08T08:30:00-07:00",
        ]
        assert free["has_more"] is True

        booked = send("POST", "/appointments", "demo-session-0001", json=BOOKING)  # step 3
        assert booked.status_code == 200
        body = booked.json()
        assert body["appointment"]["status"] == "booked"
        code = body["code"]
        assert len(code) == 8
        assert "1985" not in booked.text  # no date of birth comes back

        sam = {**BOOKING, "name": "Sam Lee", "date_of_birth": "1990-06-01"}
        full = send("POST", "/appointments", "demo-session-0002", json=sam)  # step 4
        assert (full.status_code, full.json()["code"]) == (409, "slot_unavailable")
        assert full.json()["message"] == "slot is full"

        late = {**sam, "start": "2026-12-08T19:00:00-07:00"}
        shut = send("POST", "/appointments", "demo-session-0002", json=late)  # step 5
        assert (shut.status_code, shut.json()["code"]) == (422, "outside_office_hours")

        found = send("POST", "/appointment-lookup", "demo-session-0003", json={"code": code})
        assert found.status_code == 200  # step 6
        assert (
            found.json()["grant_expires_at"] == "2026-12-07T07:15:00-07:00"
        )  # the clock is frozen
        assert found.json()["appointments"][0]["code_hint"] == code[-4:]
        appointment_id = found.json()["appointments"][0]["id"]

        change = {"start": "2026-12-08T10:00:00-07:00", "type": "annual-physical"}
        refused = send("PATCH", f"/appointments/{appointment_id}", "demo-session-0003", json=change)
        assert (refused.status_code, refused.json()["code"]) == (409, "type_change_not_allowed")

        same = {**change, "type": "follow-up"}  # step 8
        moved = send("PATCH", f"/appointments/{appointment_id}", "demo-session-0003", json=same)
        assert moved.status_code == 200
        assert moved.json()["summary"] == (
            "Move your Follow-up Visit from Tuesday 8 December at 9:00 AM MST "
            "to Tuesday 8 December at 10:00 AM MST."
        )

        for wrong in ("1985-03-05", "1985-03-06", "1985-03-07"):  # step 9
            who = {"name": "Jordan Smith", "date_of_birth": wrong}
            miss = send("POST", "/appointment-lookup", "demo-session-0009", json=who)
            assert (miss.status_code, miss.json()["code"]) == (404, "not_found")
            assert miss.json()["message"] == "No matching appointment was found."
        right = {"name": "Jordan Smith", "date_of_birth": "1985-03-04"}
        blocked = send("POST", "/appointment-lookup", "demo-session-0009", json=right)  # 9b
        assert (blocked.status_code, blocked.json()["code"]) == (429, "session_blocked")
        other = send("POST", "/appointment-lookup", "demo-session-0010", json=right)  # 9c
        assert other.status_code == 200
        assert other.json()["appointments"][0]["id"] == appointment_id  # never locked

        cancelled = send("DELETE", f"/appointments/{appointment_id}", "demo-session-0010")
        assert cancelled.json()["appointment"]["status"] == "cancelled"  # step 10
        again = send("DELETE", f"/appointments/{appointment_id}", "demo-session-0010")
        assert (again.status_code, again.json()["code"]) == (409, "invalid_transition")
        assert again.json()["message"] == "cannot cancel an appointment that is cancelled"
        record = send("GET", f"/appointments/{appointment_id}", "demo-session-0010")
        assert record.status_code == 200  # a cancelled record stays readable
        rebook = {**sam, "start": "2026-12-08T10:00:00-07:00"}
        assert send("POST", "/appointments", "demo-session-0011", json=rebook).status_code == 200

        assert send("GET", "/insurance", params={"plan": "Aetna"}).json()["result"] == "accepted"
        listed = send("GET", "/insurance", params={"plan": "Tricare"}).json()  # step 11
        assert listed["result"] == "not_listed"

    for promised in (  # the page says what the test just saw
        "`slot_unavailable`",
        '"slot is full"',
        "`outside_office_hours`",
        "`2026-12-07T07:15:00-07:00`",
        "`type_change_not_allowed`",
        "`session_blocked`",
        "`invalid_transition`",
        '"result":"accepted"',
        '"result":"not_listed"',
        "Move your Follow-up Visit from Tuesday 8 December at 9:00 AM MST to Tuesday 8 December "
        "at 10:00 AM MST.",
    ):
        assert promised in page, promised
