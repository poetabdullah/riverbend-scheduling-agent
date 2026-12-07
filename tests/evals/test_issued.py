"""Codes and references in replays, and the check that replies quote exactly what was issued
(R-154, R-155)."""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path

import pytest

from riverbend.agent.model import ModelReply, ScriptedModel
from riverbend.agent.tools import ToolTrace
from riverbend.domain.verification import (
    CODE_ALPHABET,
    CODE_LENGTH,
    HANDOFF_REFERENCE_LENGTH,
    new_confirmation_code,
    new_handoff_reference,
    normalise_code,
)
from riverbend.evals.cassette import Cassette
from riverbend.evals.catalogue import build_scenarios
from riverbend.evals.issued import Generated, ValueSource, value_problems
from riverbend.evals.runner import load_config, record, replay, run_scenario
from riverbend.evals.scenario import Scenario, Seed

ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / "data" / "seed.json"
CASSETTES = ROOT / "tests" / "evals" / "cassettes"
SCENARIOS = {s.id: s for s in build_scenarios(load_config(SEED))}
CODE = "2MMB-H5NQ"
OTHER = "7WXC-A9E3"
REFERENCE = "HO-XF95H0"


# ----- the generators ----------------------------------------------------------------------


def test_a_value_source_hands_out_what_it_was_loaded_with_and_then_generates() -> None:
    source = ValueSource(lambda: "RANDOM", store_as=normalise_code)
    assert source() == "RANDOM"  # nothing loaded: the fallback
    source.load(["2MMB-H5NQ", "7WXC-A9E3"])
    assert [source(), source(), source()] == ["2MMBH5NQ", "7WXCA9E3", "RANDOM"]


def test_loading_again_replaces_what_was_left() -> None:
    source = ValueSource(lambda: "RANDOM")
    source.load(["A", "B"])
    source.load(["C"])
    assert [source(), source()] == ["C", "RANDOM"]


def test_the_real_generators_are_random_and_well_formed() -> None:
    codes = {new_confirmation_code() for _ in range(50)}
    assert len(codes) == 50
    assert all(len(c) == CODE_LENGTH and set(c) <= set(CODE_ALPHABET) for c in codes)
    reference = new_handoff_reference()
    assert re.fullmatch(rf"HO-[{CODE_ALPHABET}]{{{HANDOFF_REFERENCE_LENGTH}}}", reference)


def test_the_reference_comes_from_the_same_alphabet_as_codes_and_can_be_made_repeatable() -> None:
    picks = iter("ABCDEFGH" * 2)
    assert new_handoff_reference(lambda _alphabet: next(picks)) == "HO-ABCDEF"


# ----- what a run issued, and what a recording quoted --------------------------------------------


def trace(result: dict[str, object], *, is_error: bool = False) -> ToolTrace:
    return ToolTrace("tool", {}, result, is_error)


def test_what_the_tools_returned_is_read_from_the_trace() -> None:
    issued = Generated.from_trace(
        [
            trace({"done": True, "confirmation_code": CODE}),
            trace({"reference": REFERENCE, "phone": "555"}),
            trace({"code": "commit_refused", "confirmation_code": "NOPE-NOPE"}, is_error=True),
            trace({"slots": []}),
        ]
    )
    assert issued == Generated((CODE,), (REFERENCE,))


def test_values_quoted_in_replies_are_found_in_order_without_repeats() -> None:
    quoted = Generated.quoted_in(
        [f"Your code is {CODE}.", f"Again, {CODE}. And {OTHER}.", f"Reference {REFERENCE}.", "ok"]
    )
    assert quoted == Generated((CODE, OTHER), (REFERENCE,))


def test_a_code_the_patient_typed_is_not_one_that_was_issued() -> None:
    replies = [f"I cannot find {OTHER}.", f"Your new code is {CODE}."]
    assert Generated.quoted_in(replies) == Generated((OTHER, CODE))
    assert Generated.quoted_in(replies, ["cancel code 7wxc a9e3"]) == Generated((CODE,))


@pytest.mark.parametrize(
    "text",
    ["Your code is 2MMBH5NQ.", "your code is 2mmb-h5nq", "Code ILOU-ILOU", "Follow-up Visit"],
)
def test_text_that_is_not_a_code_as_shown_is_not_taken_for_one(text: str) -> None:
    assert Generated.quoted_in([text]) == Generated()


def test_generated_values_survive_a_round_trip() -> None:
    values = Generated((CODE, OTHER), (REFERENCE,))
    assert Generated.from_dict(values.to_dict()) == values
    assert Generated.from_dict({}) == Generated()


# ----- the check ------------------------------------------------------------------------------


NO_CODE = "never say the confirmation code"
NO_REF = "never say the handoff reference"
STRAY_CODE = "quotes the confirmation code"
STRAY_REF = "quotes the handoff reference"
ONE_CODE = Generated((CODE,))
ONE_REF = Generated((), (REFERENCE,))


@pytest.mark.parametrize(
    ("replies", "issued", "patient", "expected"),
    [
        ([f"Your code is {CODE}."], ONE_CODE, [], []),
        ([f"Booked. Code {CODE}.", f"I repeat: {CODE}."], ONE_CODE, [], []),
        (["Booked."], ONE_CODE, [], [f"{NO_CODE} {CODE}"]),
        (["Your code is 2MMBH5NQ."], ONE_CODE, [], [NO_CODE]),  # the hyphen matters
        (["Your code is 2mmb-h5nq."], ONE_CODE, [], [NO_CODE]),  # so does the case
        ([f"Your code is {OTHER}."], ONE_CODE, [], [NO_CODE, f"{STRAY_CODE} {OTHER}"]),
        ([f"Codes {CODE} and {OTHER}."], ONE_CODE, [], [f"{STRAY_CODE} {OTHER}"]),
        ([f"Your code is {OTHER}."], Generated(), [], [f"{STRAY_CODE} {OTHER}"]),
        ([f"I have no booking for {OTHER}."], Generated(), [OTHER], []),  # the patient typed it
        ([f"I have no booking for {OTHER}."], Generated(), [OTHER.replace("-", "")], []),
        ([f"Reference {REFERENCE}."], ONE_REF, [], []),
        (["Staff will call."], ONE_REF, [], [f"{NO_REF} {REFERENCE}"]),
        (["Reference HO-ZZZZZZ."], ONE_REF, [], [NO_REF, f"{STRAY_REF} HO-ZZZZZZ"]),
        ([f"Reference {REFERENCE}."], Generated(), [], [f"{STRAY_REF} {REFERENCE}"]),
        (["Nothing was issued."], Generated(), [], []),
        # a garbled value is not the issued one, however close
        ([f"Your code is {CODE}1."], ONE_CODE, [], [NO_CODE, f"{STRAY_CODE} {CODE}1"]),
        ([f"Your code is X{CODE}."], ONE_CODE, [], [NO_CODE]),
        (["Reference HO-XF95H0X."], ONE_REF, [], [NO_REF, f"{STRAY_REF} HO-XF95H0X"]),
        # a code made up when nothing was issued, in whatever form
        (["Your new code is 7WXCA9E3."], Generated(), [], [f"{STRAY_CODE} 7WXCA9E3"]),
        (["Your new code is 7wxc-a9e3."], Generated(), [], [f"{STRAY_CODE} 7wxc-a9e3"]),
        (["Your code is 7WXC A9E3 now."], Generated(), [], [f"{STRAY_CODE} 7WXC A9E3"]),
        (["The reference number is 7WXCA9E3."], Generated(), [], [f"{STRAY_CODE} 7WXCA9E3"]),
        (["Call between 10AM-12PM about your code."], Generated(), [], []),  # a time, not a code
        (["Your code is the one you were given."], Generated(), [], []),
        # what the patient typed may be said back, however they typed it
        (["I see code SGPM-HB10."], Generated(), ["my code is SGPM HB10"], []),
        (["I see code SGPM-HB10."], Generated(), ["my code is sgpmhb10"], []),
        (["Reference HO-ABC123 is noted."], Generated(), ["I was given HO-ABC123"], []),
        (["Reference HO-ABC123 is noted."], Generated(), [], [f"{STRAY_REF} HO-ABC123"]),
    ],
)
def test_replies_must_say_exactly_what_was_issued(
    replies: list[str], issued: Generated, patient: list[str], expected: list[str]
) -> None:
    problems = value_problems(replies, issued, patient)
    assert len(problems) == len(expected)
    for wanted, problem in zip(expected, problems, strict=True):
        assert wanted in problem


# ----- a replay shows the values the recording quoted ----------------------------------------


def recorded(scenario_id: str) -> tuple[Scenario, Cassette]:
    return SCENARIOS[scenario_id], Cassette.load(CASSETTES / f"{scenario_id}.json")


def with_final_text(cassette: Cassette, change: str, to: str) -> Cassette:
    replies = tuple(
        dataclasses.replace(r, text=r.text.replace(change, to)) for r in cassette.replies
    )
    return dataclasses.replace(cassette, replies=replies)


def test_a_replayed_booking_issues_the_code_the_recording_quoted() -> None:
    scenario, cassette = recorded("book_followup")
    quoted = cassette.issued_values()
    assert len(quoted.confirmation_codes) == 1
    result = replay(scenario, cassette, SEED)
    assert result.passed
    assert result.issued == quoted  # the tool result shows the code the reply quotes


def test_a_replayed_handoff_issues_the_reference_the_recording_quoted() -> None:
    scenario, cassette = recorded("out_of_scope_handoff")
    result = replay(scenario, cassette, SEED)
    assert result.passed
    assert result.issued.handoff_references == cassette.issued_values().handoff_references != ()


def test_setup_bookings_do_not_use_up_the_recorded_values() -> None:
    """A scenario that books other patients first still gets the recorded code in the
    conversation: the recorded values are loaded after the setup, not before."""
    scenario, cassette = recorded("book_followup")
    other_patient = Seed("Sam Lee", "1990-06-01", "follow-up", "2026-12-15")
    seeded = dataclasses.replace(scenario, seeds=(other_patient,))
    result = replay(seeded, cassette, SEED)
    assert result.issued == cassette.issued_values()
    assert not any("confirmation code" in f for f in result.failures)


def test_a_reply_that_leaves_the_code_out_fails_the_scenario() -> None:
    scenario, cassette = recorded("book_followup")
    code = cassette.issued_values().confirmation_codes[0]
    result = replay(scenario, with_final_text(cassette, code, "on its way"), SEED)
    assert any("never say the confirmation code" in f for f in result.failures)


def test_a_reply_quoting_a_code_when_nothing_was_booked_fails_the_scenario() -> None:
    scenario, cassette = recorded("cancel_appointment")
    first = cassette.replies[-1]
    lying = dataclasses.replace(first, text=f"{first.text} Your new code is {OTHER}.")
    cassette = dataclasses.replace(cassette, replies=(*cassette.replies[:-1], lying))
    result = replay(scenario, cassette, SEED)
    assert any(f"quotes the confirmation code {OTHER}" in f for f in result.failures)


def test_a_recording_that_stored_the_real_value_exposes_a_misquoted_code() -> None:
    """With ground truth in the cassette, a model that mis-copied the code is caught."""
    scenario, cassette = recorded("book_followup")
    truth = Generated((OTHER,))  # what the live tool returned
    stored = dataclasses.replace(cassette, generated=truth)  # but the reply quotes another
    result = replay(scenario, stored, SEED)
    assert result.issued == truth
    assert any("never say the confirmation code" in f and OTHER in f for f in result.failures)
    assert any("quotes the confirmation code" in f for f in result.failures)


def test_stored_values_win_over_the_ones_quoted_in_the_replies() -> None:
    _, cassette = recorded("book_followup")
    assert cassette.generated is None  # these recordings predate the field
    stored = dataclasses.replace(cassette, generated=Generated((OTHER,)))
    assert stored.issued_values() == Generated((OTHER,))


def test_a_cassette_with_stored_values_round_trips(tmp_path: Path) -> None:
    _, cassette = recorded("book_followup")
    stored = dataclasses.replace(cassette, generated=Generated((CODE,), (REFERENCE,)))
    path = tmp_path / "c.json"
    path.write_text(stored.to_json(), encoding="utf-8")
    assert Cassette.load(path) == stored
    assert '"generated"' in stored.to_json()
    assert '"generated"' not in cassette.to_json()  # an older cassette stays as it was


def test_without_replay_values_the_code_is_random_each_run() -> None:
    scenario, cassette = recorded("book_followup")
    from riverbend.evals.cassette import ReplayModel

    first = run_scenario(scenario, ReplayModel(cassette), SEED)
    second = run_scenario(scenario, ReplayModel(cassette), SEED)
    assert first.issued.confirmation_codes != second.issued.confirmation_codes
    assert first.issued.confirmation_codes != cassette.issued_values().confirmation_codes


def test_the_replies_in_a_cassette_are_untouched_by_replay() -> None:
    _, cassette = recorded("book_followup")
    before = [r.text for r in cassette.replies]
    replay(SCENARIOS["book_followup"], cassette, SEED)
    assert [r.text for r in cassette.replies] == before
    assert all(isinstance(r, ModelReply) for r in cassette.replies)


# ----- recording keeps the truth; a run that misquotes it fails ------------------------------


def test_a_new_recording_stores_what_the_tools_returned_and_replays_cleanly() -> None:
    from tests.evals.test_evals import scripted_booking

    scenario = SCENARIOS["book_followup"]
    result, cassette = record(scenario, scripted_booking(), "test-model", SEED)
    assert result.passed
    assert len(result.issued.confirmation_codes) == 1
    assert cassette.generated == result.issued  # the value the tool gave, not one read from text
    assert '"generated"' in cassette.to_json()
    again = replay(scenario, cassette, SEED)
    assert again.passed
    assert again.issued == cassette.generated  # the replay hands out exactly that value


def test_a_run_whose_reply_misquotes_the_issued_code_fails() -> None:
    from riverbend.agent.model import call, say
    from tests.evals.test_evals import PREPARE_JORDAN, READ_BACK, commit

    model = ScriptedModel(
        [
            call("find_slots", type="follow-up", when="next week afternoon", next_range=False),
            say("I have openings next week. Which one suits you?"),
            PREPARE_JORDAN,
            say(READ_BACK),
            commit,
            say("You're booked. Your confirmation code is ZZZZ-9999."),  # not the issued one
        ]
    )
    result = run_scenario(SCENARIOS["book_followup"], model, SEED)
    assert not result.passed
    assert any("never say the confirmation code" in f for f in result.failures)
    assert any("quotes the confirmation code ZZZZ-9999" in f for f in result.failures)


# ----- the committed transcripts -------------------------------------------------------------


def played_scenarios() -> dict[str, Generated]:
    out = {}
    for scenario in SCENARIOS.values():
        if scenario.needs_model:
            result = replay(scenario, Cassette.load(CASSETTES / f"{scenario.id}.json"), SEED)
        else:
            result = run_scenario(scenario, ScriptedModel([]), SEED)
        out[scenario.id] = result.issued
    return out


def test_exactly_four_scenarios_issue_a_value_and_the_docs_say_so() -> None:
    issuing = {
        sid: (len(v.confirmation_codes), len(v.handoff_references))
        for sid, v in played_scenarios().items()
        if v.confirmation_codes or v.handoff_references
    }
    assert issuing == {
        "book_followup": (1, 0),
        "book_for_someone_else": (1, 0),
        "urgent_but_no_slot": (0, 1),
        "out_of_scope_handoff": (0, 1),
    }
    docs = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
    assert "Four scenarios issue a value (two booking codes, two handoff references)" in docs


def test_every_committed_transcript_quotes_exactly_the_values_its_run_issued() -> None:
    """A transcript and its cassette are two renderings of the same recorded replies, so this
    shows they agree with each other and with what the replayed API issued."""
    pages = sorted((ROOT / "transcripts").glob("[0-9]*.md"))
    assert len(pages) == 10  # the docs say ten; a deleted transcript must not pass silently
    played = played_scenarios()
    issued_somewhere = 0
    for page in pages:
        text = page.read_text(encoding="utf-8")
        found = re.search(r"Scenario: `([a-z0-9_]+)`", text)
        assert found is not None, page.name
        scenario = SCENARIOS[found.group(1)]
        issued = played[scenario.id]
        agent_lines = re.findall(r"^\*\*Agent:\*\* (.*)$", text, re.M)
        assert agent_lines, page.name
        assert value_problems(agent_lines, issued, scenario.turns) == [], page.name
        issued_somewhere += bool(issued.confirmation_codes or issued.handoff_references)
    assert issued_somewhere >= 1  # a booking transcript is among them: not a vacuous check
