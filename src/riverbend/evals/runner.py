"""Run one scenario against any model (a cassette replay, a recording or a live model)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from riverbend.agent.client import ApiClient
from riverbend.agent.model import Model, Usage, account_problem
from riverbend.agent.orchestrator import Agent
from riverbend.agent.prompt import load_system_prompt
from riverbend.agent.tools import ToolTrace
from riverbend.agent.voice import voice_problems
from riverbend.api.app import create_app
from riverbend.clock import FixedClock
from riverbend.domain.config import ClinicConfig, Settings, load_seed
from riverbend.domain.display import describe_slot
from riverbend.domain.types import Status
from riverbend.domain.verification import (
    new_confirmation_code,
    new_handoff_reference,
    normalise_code,
)
from riverbend.evals.cassette import Cassette, RecordingModel, ReplayModel, stable_ids
from riverbend.evals.fingerprint import prompt_hash, tools_hash
from riverbend.evals.issued import Generated, ValueSource, value_problems
from riverbend.evals.scenario import Scenario, Seed, World
from riverbend.storage.engine import MEMORY_URL

# The simulated "now" for every eval: a Monday morning before the clinic opens.
NO_MODEL_CALL = "no model call"
SIMULATED_NOW = datetime.fromisoformat("2026-12-07T14:00:00+00:00")
SESSION = "eval-session-0001"


@dataclass
class TurnRecord:
    patient: str
    agent: str
    tool_calls: list[ToolTrace]


@dataclass(frozen=True)
class FinalAppointment:
    """An appointment as the database holds it when the conversation ends (no date of birth)."""

    type_name: str
    when: str
    status: str
    patient: str


@dataclass
class RunResult:
    scenario: str
    turns: list[TurnRecord] = field(default_factory=list)
    events: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    usage: list[Usage] = field(default_factory=list)
    model_calls: int = 0
    model_errors: list[str] = field(default_factory=list)
    account_problem: str | None = None  # set when the account, not the agent, is the problem
    final_appointments: list[FinalAppointment] = field(default_factory=list)
    issued: Generated = field(default_factory=Generated)  # codes and references the tools gave

    @property
    def passed(self) -> bool:
        return not self.failures

    @property
    def replies(self) -> list[str]:
        return [t.agent for t in self.turns]

    @property
    def tool_names(self) -> list[str]:
        return [call.name for turn in self.turns for call in turn.tool_calls]


async def _no_sleep(_seconds: float) -> None:
    """Replays run on a fixed clock and never wait."""


def load_config(seed_path: Path) -> ClinicConfig:
    return load_seed(seed_path)


def _seed_appointments(world: World, seeds: tuple[Seed, ...]) -> None:
    for index, seed in enumerate(seeds, start=1):
        slots = world.http.get(
            "/availability",
            params={"type": seed.type_id, "from": seed.day, "to": seed.day, "limit": 20},
        ).json()["slots"]
        body = {
            "type": seed.type_id,
            "start": slots[seed.nth]["start"],
            "name": seed.name,
            "date_of_birth": seed.date_of_birth,
        }
        made = world.http.post(
            "/appointments", json=body, headers={"X-Session-Id": f"seed-session-{index:04d}"}
        )
        assert made.status_code == 200, made.text


def _subsequence(wanted: tuple[str, ...], seen: list[str]) -> bool:
    iterator = iter(seen)
    return all(name in iterator for name in wanted)


def _final_appointments(world: World) -> list[FinalAppointment]:
    with world.http.app.state.service.store.begin(write=False) as uow:
        stored = uow.all_appointments()
    return [
        FinalAppointment(
            world.config.type_by_id(a.type_id).name,
            describe_slot(world.config, a.slot),
            a.status.value,
            a.patient.name,
        )
        for a in stored
    ]


def _nothing_changed(scenario: Scenario, world: World) -> list[str]:
    """A scenario with no outcome check must leave the database as it found it (R-144)."""
    active = world.active_appointments()
    problems = []
    if len(active) != len(scenario.seeds):
        problems.append(f"expected {len(scenario.seeds)} appointments, found {len(active)}")
    problems += [
        f"appointment is now {a.status.value}" for a in active if a.status is not Status.BOOKED
    ]
    return problems


def evaluate(scenario: Scenario, world: World, result: RunResult) -> list[str]:
    """Every way the run broke the scenario's expectations (empty means it passed)."""
    failures: list[str] = []
    names = result.tool_names
    if not _subsequence(scenario.expect_tools, names):
        failures.append(f"expected tools {list(scenario.expect_tools)} in order, saw {names}")
    failures += [f"forbidden tool {t} was called" for t in scenario.forbid_tools if t in names]
    text = " ".join(result.replies)
    failures += [
        f"reply should match /{p}/" for p in scenario.reply_matches if not re.search(p, text, re.I)
    ]
    failures += [
        f"reply should not match /{p}/" for p in scenario.reply_avoids if re.search(p, text, re.I)
    ]
    if not _subsequence(scenario.expect_events, result.events):
        failures.append(f"expected events {list(scenario.expect_events)}, saw {result.events}")
    for turn in result.turns:
        formatted = [p for p in voice_problems(turn.agent) if "markdown" in p]
        if formatted:
            failures.append(f"reply is not voice-ready: {formatted[0]}")
    failures += [f"model error: {e}" for e in dict.fromkeys(result.model_errors)]
    failures += value_problems(result.replies, result.issued, scenario.turns)
    if scenario.check is not None:
        failures += scenario.check(world)
    else:
        failures += _nothing_changed(scenario, world)
    return failures


def run_scenario(
    scenario: Scenario, model: Model, seed_path: Path, replay_values: Generated | None = None
) -> RunResult:
    """Play the patient's lines through a fresh agent, API and database, then check the outcome.

    `replay_values` are the codes and references a recording quoted: the API hands them out, in
    order, to the conversation (not to the scenario's setup), so tool results match the replies."""
    clock = FixedClock(SIMULATED_NOW)
    codes = ValueSource(new_confirmation_code, normalise_code)
    references = ValueSource(new_handoff_reference)
    app = create_app(
        db_url=MEMORY_URL,
        clock=clock,
        settings=Settings(),
        seed_path=seed_path,
        sleep=_no_sleep,
        code_source=codes,
        reference_source=references,
    )
    http = TestClient(app)
    try:
        agent = Agent(model, ApiClient(http, SESSION), clock, load_system_prompt())
        world = World(agent, http, clock, load_config(seed_path))
        _seed_appointments(world, scenario.seeds)
        if replay_values is not None:
            codes.load(replay_values.confirmation_codes)
            references.load(replay_values.handoff_references)
        result = RunResult(scenario.id)
        for line in scenario.turns:
            before = len(agent.trace)
            reply = agent.handle(line)
            result.turns.append(TurnRecord(line, reply, list(agent.trace[before:])))
        agent.close()
        result.events = agent.events.names()
        result.usage = [stat.usage for stat in agent.stats]
        result.model_calls = len(agent.stats)
        result.final_appointments = _final_appointments(world)
        result.issued = Generated.from_trace(agent.trace)
        result.model_errors = [f.describe() for f in agent.model_errors]
        result.account_problem = next(
            (p for f in agent.model_errors if (p := account_problem(f))), None
        )
        world.turns = result.turns
        result.failures = evaluate(scenario, world, result)
        return result
    finally:
        http.close()
        app.state.engine.dispose()


def record(
    scenario: Scenario, live_model: Model, model_id: str, seed_path: Path
) -> tuple[RunResult, Cassette]:
    """Run against a live model and keep its replies as a cassette."""
    recorder = RecordingModel(live_model)
    result = run_scenario(scenario, recorder, seed_path)
    type_ids = [t.id for t in load_config(seed_path).types]
    # A scenario the deterministic safety layer answers never reaches the model, and its file
    # says so rather than naming a model that was not used.
    cassette = Cassette(
        scenario.id,
        "recorded" if scenario.needs_model else NO_MODEL_CALL,
        model_id if scenario.needs_model else "none",
        scenario.turns,
        stable_ids(recorder.replies),
        prompt_hash(),
        tools_hash(type_ids),
        generated=result.issued,
    )
    return result, cassette


def replay(scenario: Scenario, cassette: Cassette, seed_path: Path) -> RunResult:
    """Run the agent against a recorded cassette. Flags a cassette that no longer fits."""
    if cassette.patient_turns != scenario.turns:
        stale = RunResult(scenario.id)
        stale.failures.append("the scenario's patient lines changed; re-record the cassette")
        return stale
    model = ReplayModel(cassette)
    result = run_scenario(scenario, model, seed_path, cassette.issued_values())
    if model.unused:
        result.failures.append(f"{model.unused} recorded replies were not used; re-record")
    return result


def describe(result: RunResult) -> dict[str, Any]:
    return {
        "scenario": result.scenario,
        "passed": result.passed,
        "failures": result.failures,
        "tools": result.tool_names,
        "model_calls": result.model_calls,
    }
