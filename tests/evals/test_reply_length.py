"""Reply length is a target, not a gate (R-132): it is counted per scenario and reported in
docs/TESTING.md, and the report here is checked against the recordings so it cannot go stale.

Nothing below fails a run for a long reply, because the recorded replies cannot be re-recorded."""

from __future__ import annotations

import re
from pathlib import Path

from riverbend.agent.model import ScriptedModel
from riverbend.agent.safety import SafetyKind, safety_message
from riverbend.agent.voice import over_length_target
from riverbend.evals.cassette import Cassette
from riverbend.evals.catalogue import build_scenarios
from riverbend.evals.runner import RunResult, load_config, replay, run_scenario

ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / "data" / "seed.json"
CASSETTES = ROOT / "tests" / "evals" / "cassettes"
OVER = "reply_length_over_target"
FIXED = {safety_message(kind) for kind in SafetyKind}  # written in code, not by the model


def model_replies(result: RunResult) -> list[str]:
    """The replies the model wrote: the fixed 911 and 988 messages are not its words."""
    return [reply for reply in result.replies if reply not in FIXED]


def played() -> dict[str, RunResult]:
    out = {}
    for scenario in build_scenarios(load_config(SEED)):
        if scenario.needs_model:
            out[scenario.id] = replay(
                scenario, Cassette.load(CASSETTES / f"{scenario.id}.json"), SEED
            )
        else:
            out[scenario.id] = run_scenario(scenario, ScriptedModel([]), SEED)
    return out


def reported() -> dict[str, tuple[int, int]]:
    text = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
    section = text.split("### Reply length", 1)[1].split("\n#", 1)[0]
    rows = re.findall(r"^\| `([a-z0-9_]+)` \| (\d+) \| (\d+) \|$", section, re.M)
    return {name: (int(replies), int(over)) for name, replies, over in rows}


def test_the_reply_length_report_in_the_docs_matches_the_recordings() -> None:
    actual = {
        sid: (len(model_replies(result)), result.events.count(OVER))
        for sid, result in played().items()
    }
    assert reported() == actual, "reply lengths changed: update the table in docs/TESTING.md"


def test_long_replies_are_counted_and_never_fail_a_scenario() -> None:
    results = played()
    assert sum(r.events.count(OVER) for r in results.values()) >= 1  # the metric is not vacuous
    for result in results.values():
        assert not any("sentences" in failure for failure in result.failures)


def test_the_events_agree_with_the_replies_they_describe() -> None:
    for result in played().values():
        assert result.events.count(OVER) == sum(
            over_length_target(r) for r in model_replies(result)
        )
