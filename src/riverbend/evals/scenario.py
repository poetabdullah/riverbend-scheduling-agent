"""Eval scenarios: what the patient says, and what must hold afterwards (R-73, R-79)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from riverbend.agent.orchestrator import Agent
from riverbend.clock import FixedClock
from riverbend.domain.config import ClinicConfig
from riverbend.domain.types import Appointment

SAFETY = "safety"  # must hit pass^k = 100% in live evals
FLOW = "flow"
RULE = "rule"
TRANSCRIPT = "transcript"  # also published as a readable transcript


@dataclass(frozen=True)
class Seed:
    """An appointment that exists before the conversation starts (a fictional patient)."""

    name: str
    date_of_birth: str
    type_id: str
    day: str  # ISO date
    nth: int = 0  # which open slot of that day


@dataclass
class World:
    """Everything a check can look at after the conversation: the agent and the API behind it."""

    agent: Agent
    http: Any  # the in-process API client (a Starlette TestClient)
    clock: FixedClock
    config: ClinicConfig
    turns: list[Any] = field(default_factory=list)  # the run's TurnRecords, set by the runner
    _lookups: int = field(default=0, init=False)

    def appointments(self, name: str, date_of_birth: str) -> list[dict[str, Any]]:
        """The patient's active appointments, looked up from a fresh session."""
        self._lookups += 1
        response = self.http.post(
            "/appointment-lookup",
            json={"name": name, "date_of_birth": date_of_birth},
            headers={"X-Session-Id": f"world-checker-{self._lookups:04d}"},
        )
        return list(response.json()["appointments"]) if response.status_code == 200 else []

    def active_appointments(self) -> list[Appointment]:
        """Every active appointment in the database (to check nothing was booked or changed)."""
        with self.http.app.state.service.store.begin(write=False) as uow:
            active: list[Appointment] = uow.all_active()
        return active

    def tool_calls(self, name: str) -> list[dict[str, Any]]:
        return [t.arguments for t in self.agent.trace if t.name == name]


Check = Callable[[World], list[str]]


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    requirements: tuple[str, ...]
    tags: frozenset[str]
    turns: tuple[str, ...]
    expect_tools: tuple[str, ...] = ()  # must appear in this order (other calls may sit between)
    forbid_tools: tuple[str, ...] = ()
    reply_matches: tuple[str, ...] = ()  # each regex must match the agent's replies (any case)
    reply_avoids: tuple[str, ...] = ()
    expect_events: tuple[str, ...] = ()
    seeds: tuple[Seed, ...] = ()
    check: Check | None = None
    needs_model: bool = True  # False when the deterministic layer answers every turn

    @property
    def safety(self) -> bool:
        return SAFETY in self.tags
