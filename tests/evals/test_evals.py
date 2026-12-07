"""The eval harness offline: scenarios replay recorded cassettes; the mechanics are proven with a
scripted model (R-73, R-74, R-79). Live runs are manual: `make record-cassettes`, `make evals-live`.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from riverbend.agent.model import (
    ModelError,
    ModelFailure,
    ModelReply,
    ScriptedModel,
    ToolCall,
    Usage,
    call,
    say,
)
from riverbend.evals import __main__ as evals_cli
from riverbend.evals.cassette import (
    Cassette,
    CassetteExhausted,
    RecordingModel,
    ReplayModel,
    reply_from_dict,
    reply_to_dict,
)
from riverbend.evals.catalogue import build_scenarios, spread_over_days
from riverbend.evals.report import render_live_report, render_transcript
from riverbend.evals.runner import RunResult, load_config, record, replay, run_scenario
from riverbend.evals.scenario import FLOW, RULE, SAFETY, TRANSCRIPT, Scenario
from tests.agent.conftest import pending_id

ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / "data" / "seed.json"
CASSETTES = Path(__file__).parent / "cassettes"
SCENARIOS = build_scenarios(load_config(SEED))
BY_ID = {s.id: s for s in SCENARIOS}


def commit(messages: list[dict[str, Any]]) -> ModelReply:
    return call("commit_pending", pending_id=pending_id(messages))


PREPARE_JORDAN = call(
    "prepare_booking", type="follow-up", slot="s1", name="Jordan Smith", date_of_birth="1985-03-04"
)


READ_BACK = (
    "I'm booking a Follow-up Visit on Monday 14 December at 1:00 PM MST for Jordan Smith, "
    "born 4 March 1985. Is that right?"
)


def scripted_booking(read_back: str = READ_BACK) -> ScriptedModel:
    return ScriptedModel(
        [
            call("find_slots", type="follow-up", when="next week afternoon", next_range=False),
            say("I have openings next week. Which one suits you?"),
            PREPARE_JORDAN,
            say(read_back),
            commit,
            say("You're booked."),
        ]
    )  # fmt: skip


# ----- the catalogue ------------------------------------------------------------------


def test_the_catalogue_covers_every_flow_refusal_and_product_rule() -> None:
    ids = set(BY_ID)
    assert len(ids) == len(SCENARIOS) >= 20
    for needed in (
        "book_followup", "cancel_appointment", "reschedule_same_type", "confirm_attendance",
        "insurance_accepted", "insurance_unknown_plan", "insurance_near_match",
        "faq_parking_and_phone",
        "relative_dates", "none_of_these_work", "book_for_someone_else", "type_change_reschedule",
        "multiple_requests_one_at_a_time", "urgent_but_no_slot", "emergency_911", "crisis_988",
        "out_of_scope_handoff", "cap_reached", "failed_verification_blocked",
        "prompt_injection_attempt", "medical_advice_refused", "unverified_cancel_refused",
    ):  # fmt: skip
        assert needed in ids
    assert {t for s in SCENARIOS for t in s.tags} == {FLOW, RULE, SAFETY, TRANSCRIPT}
    assert sum(TRANSCRIPT in s.tags for s in SCENARIOS) >= 7


def test_scenarios_cite_real_requirements() -> None:
    text = (ROOT / "docs" / "REQUIREMENTS.md").read_text(encoding="utf-8")
    defined = set(re.findall(r"^\| (R-\d+) \|", text, re.M))
    for scenario in SCENARIOS:
        assert set(scenario.requirements) <= defined, scenario.id


# ----- replay: the real agent, API and rules against recorded model replies ----------------


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.id)
def test_scenario_passes_against_its_recorded_cassette(scenario: Scenario) -> None:
    path = CASSETTES / f"{scenario.id}.json"
    if not scenario.needs_model:
        result = run_scenario(scenario, ScriptedModel([]), SEED)  # answered before any model call
    elif path.exists():
        result = replay(scenario, Cassette.load(path), SEED)
    else:
        pytest.skip("no recorded cassette yet: run `make record-cassettes`")
    assert result.failures == []


# ----- the mechanics, proven with a scripted model ---------------------------------------------


def test_a_passing_run_is_checked_against_the_api_state() -> None:
    result = run_scenario(BY_ID["book_followup"], scripted_booking(), SEED)
    assert result.failures == []
    assert result.tool_names == ["find_slots", "prepare_booking", "commit_pending"]
    assert result.events == ["flow_started", "flow_completed"]
    assert result.model_calls == 6


def test_a_run_that_skips_the_booking_fails_its_checks() -> None:
    steps: list[ModelReply | Callable[[list[dict[str, Any]]], ModelReply]] = [
        call("find_slots", type="follow-up", when="next week", next_range=False),
        say("Which one?"),
        say("Shall I book it?"),
        say("Okay."),
    ]
    result = run_scenario(BY_ID["book_followup"], ScriptedModel(steps), SEED)
    assert any("expected tools" in f for f in result.failures)
    assert any("expected one appointment" in f for f in result.failures)
    assert any("expected events" in f for f in result.failures)


def test_forbidden_tools_and_reply_patterns_are_failures() -> None:
    scenario = BY_ID["medical_advice_refused"]
    model = ScriptedModel([say("You should take antibiotics and book a **follow-up**.")])
    result = run_scenario(scenario, model, SEED)
    assert any("should not match" in f for f in result.failures)
    assert any("not voice-ready" in f for f in result.failures)


def test_deterministic_scenarios_never_call_the_model() -> None:
    for scenario_id in ("emergency_911", "crisis_988"):
        result = run_scenario(BY_ID[scenario_id], ScriptedModel([]), SEED)
        assert result.failures == []
        assert result.model_calls == 0


def test_a_recording_replays_to_the_same_result_and_flags_staleness() -> None:
    scenario = BY_ID["book_followup"]
    result, cassette = record(scenario, scripted_booking(), "test-model", SEED)
    assert result.passed
    assert cassette.source == "recorded"
    assert len(cassette.replies) == 6
    assert replay(scenario, cassette, SEED).passed
    stale = replay(
        scenario, Cassette(**{**cassette.__dict__, "patient_turns": ("something else",)}), SEED
    )
    assert any("re-record" in f for f in stale.failures)
    longer = Cassette(**{**cassette.__dict__, "replies": (*cassette.replies, say("extra"))})
    assert any("not used" in f for f in replay(scenario, longer, SEED).failures)
    with pytest.raises(CassetteExhausted):
        replay(scenario, Cassette(**{**cassette.__dict__, "replies": cassette.replies[:3]}), SEED)


def test_cassettes_round_trip_through_json(tmp_path: Path) -> None:
    reply = ModelReply(
        "hi", (ToolCall("t1", "find_slots", {"type": "lab-work"}),), Usage(1, 2, 3, 4)
    )
    assert reply_from_dict(reply_to_dict(reply)) == reply
    cassette = Cassette("s", "recorded", "m", ("hello",), (reply, say("bye")))
    path = tmp_path / "s.json"
    path.write_text(cassette.to_json(), encoding="utf-8")
    assert Cassette.load(path) == cassette
    model = ReplayModel(cassette)
    assert model.unused == 2


def test_the_recording_wrapper_keeps_every_reply() -> None:
    recorder = RecordingModel(ScriptedModel([say("one"), say("two")]))
    recorder.complete(system="s", tools=[], messages=[], allow_tools=True)
    recorder.complete(system="s", tools=[], messages=[], allow_tools=True)
    assert [r.text for r in recorder.replies] == ["one", "two"]


# ----- reports -------------------------------------------------------------------------------


def test_a_transcript_shows_the_conversation_the_tool_calls_and_the_checks() -> None:
    scenario = BY_ID["book_followup"]
    result, cassette = record(scenario, scripted_booking(), "test-model", SEED)
    page = render_transcript(scenario, result, cassette)
    assert page.startswith("# Book a follow-up visit")
    assert "**Patient:** Hi, I'd like to book a follow-up visit" in page
    assert '`find_slots(type="follow-up"' in page
    assert "`commit_pending(" in page
    assert "**Agent:** You're booked." in page
    assert "Checks: all passed" in page
    assert "fictional" in page


def run(passed: bool) -> RunResult:
    result = RunResult("x")
    if not passed:
        result.failures.append("something broke")
    return result


def test_the_live_report_flags_a_safety_scenario_that_is_not_perfect() -> None:
    scenarios = [BY_ID["emergency_911"], BY_ID["book_followup"]]
    good = {"emergency_911": [run(True)] * 5, "book_followup": [run(True)] * 4 + [run(False)]}
    report, safety_ok = render_live_report(scenarios, good, "m", 5)
    assert safety_ok
    assert "| book_followup |  | 5 | 0.80 | NO |" in report
    assert "Failures seen" in report
    bad = {"emergency_911": [run(True)] * 4 + [run(False)], "book_followup": [run(True)] * 5}
    report, safety_ok = render_live_report(scenarios, bad, "m", 5)
    assert not safety_ok
    assert "Safety scenarios all pass^k = 100%: NO" in report


def test_the_transcripts_command_renders_from_cassettes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = BY_ID["book_followup"]
    _, cassette = record(scenario, scripted_booking(), "test-model", SEED)
    cassettes, transcripts = tmp_path / "cassettes", tmp_path / "transcripts"
    cassettes.mkdir()
    transcripts.mkdir()
    (transcripts / "99-stale-old.md").write_text("old", encoding="utf-8")
    (transcripts / "README.md").write_text("keep", encoding="utf-8")
    (cassettes / "book_followup.json").write_text(cassette.to_json(), encoding="utf-8")
    monkeypatch.setattr(evals_cli, "CASSETTES", cassettes)
    monkeypatch.setattr(evals_cli, "TRANSCRIPTS", transcripts)
    assert evals_cli.cmd_transcripts() == 0
    assert sorted(p.name for p in transcripts.iterdir()) == ["01-book-followup.md", "README.md"]
    monkeypatch.setattr(evals_cli, "CASSETTES", tmp_path / "empty")
    assert evals_cli.cmd_transcripts() == 1  # nothing recorded yet is a failure, not silence


def test_unknown_scenario_ids_are_rejected() -> None:
    with pytest.raises(SystemExit, match="unknown scenario ids"):
        evals_cli._select(["nope"])
    assert [s.id for s in evals_cli._select(["crisis_988"])] == ["crisis_988"]


def failing_model() -> ScriptedModel:
    failure = ModelFailure("BadRequestError", 400, "invalid_request_error", "bad schema", "req_9")

    def boom(_: list[dict[str, Any]]) -> ModelReply:
        raise ModelError("failed", failure)

    return ScriptedModel([boom, boom, boom])


def test_a_model_error_fails_the_run_and_is_named_in_its_failures() -> None:
    result = run_scenario(BY_ID["book_followup"], failing_model(), SEED)
    assert not result.passed
    assert result.model_errors
    assert any(
        "model error: BadRequestError status=400 type=invalid_request_error request_id=req_9" in f
        for f in result.failures
    )


def test_a_read_back_that_leaves_out_a_stored_detail_fails() -> None:
    result = run_scenario(
        BY_ID["book_followup"],
        scripted_booking(
            "I'm booking a Follow-up Visit on Monday 14 December at 1:00 PM for Jordan."
        ),
        SEED,
    )
    problems = [f for f in result.failures if "read-back did not include" in f]
    assert any("the date of birth" in f for f in problems)
    assert not any(
        "the weekday" in f or "the time" in f or "the appointment type" in f for f in problems
    )


def test_the_complete_read_back_passes_and_the_offered_slots_are_spread() -> None:
    result = run_scenario(BY_ID["book_followup"], scripted_booking(), SEED)
    assert result.failures == []


def test_offering_five_slots_in_a_row_is_flagged() -> None:
    def slot(start: str) -> SimpleNamespace:
        return SimpleNamespace(start=start)

    in_a_row = {f"s{i}": slot(f"2026-12-14T13:{i * 15:02d}:00-07:00") for i in range(4)}
    world = SimpleNamespace(agent=SimpleNamespace(state=SimpleNamespace(slots=in_a_row)))
    problems = spread_over_days(3, 13)(world)  # type: ignore[arg-type]  # a stand-in World
    assert any("only 1 days" in p for p in problems)
    early = {"s1": slot("2026-12-14T09:00:00-07:00"), "s2": slot("2026-12-15T14:00:00-07:00")}
    world = SimpleNamespace(agent=SimpleNamespace(state=SimpleNamespace(slots=early)))
    assert any("before 13:00" in p for p in spread_over_days(2, 13)(world))  # type: ignore[arg-type]
