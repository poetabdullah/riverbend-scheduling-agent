"""Demos that need no model and no credits (R-152, R-153).

`play` replays every recorded scenario in the terminal through the real agent, API and rules,
using the cassette replies in place of the model. `serve_demo_api` runs the real API on localhost
with a fresh database and a frozen clock, so the manual steps in docs/DEMO.md repeat exactly.
"""

from __future__ import annotations

import json
import textwrap
from collections.abc import Callable, Sequence
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from riverbend.agent.model import ScriptedModel
from riverbend.agent.tools import ToolTrace
from riverbend.api.app import create_app
from riverbend.clock import FixedClock
from riverbend.domain.config import Settings
from riverbend.evals.cassette import Cassette
from riverbend.evals.fingerprint import prompt_hash, revision_note
from riverbend.evals.runner import SIMULATED_NOW, RunResult, replay, run_scenario
from riverbend.evals.scenario import Scenario
from riverbend.storage.engine import file_url

WIDTH = 100
RULE = "=" * WIDTH
THIN = "-" * WIDTH
DEMO_SESSION = "demo-session-0001"
MAX_RESULT = 150


def _flushed(text: str) -> None:
    print(text, flush=True)  # the URL must appear at once, even when output is piped


def _argument(value: object) -> str:
    return f'"{value}"' if isinstance(value, str) else json.dumps(value)


def short_result(call: ToolTrace) -> str:
    """A one-line summary of a tool's result, for people watching the demo."""
    result = call.result
    if call.is_error:
        return f"error {result.get('code')}: {result.get('message')}"
    if "slots" in result:
        offered = "; ".join(f"{s['slot']} {s['when']}" for s in result["slots"])
        return f"{len(result['slots'])} slots: {offered}" if offered else "no slots"
    if "appointments" in result:
        return f"verified, {len(result['appointments'])} appointment(s)"
    if "read_back" in result:
        return f"read-back: {result['read_back']}"
    if result.get("done"):
        code = f", code {result['confirmation_code']}" if "confirmation_code" in result else ""
        return f"done: {result['when']} is {result['status']}{code}"
    text = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    return text if len(text) <= MAX_RESULT else text[: MAX_RESULT - 3] + "..."


def tool_line(call: ToolTrace) -> str:
    arguments = ", ".join(f"{k}={_argument(v)}" for k, v in call.arguments.items() if v is not None)
    return f"    tool  {call.name}({arguments})\n          -> {short_result(call)}"


def _wrapped(label: str, text: str) -> str:
    return textwrap.fill(text, width=WIDTH, initial_indent=f"{label:<9}", subsequent_indent=" " * 9)


def _hanging(text: str) -> str:
    return textwrap.fill(text, width=WIDTH, subsequent_indent="    ")


def _show(result: RunResult, header: str, write: Callable[[str], None]) -> None:
    write(f"\n{RULE}\n{header}\n{THIN}")
    for turn in result.turns:
        write(_wrapped("PATIENT", turn.patient))
        for call in turn.tool_calls:
            write(tool_line(call))
        write(_wrapped("AGENT", turn.agent) + "\n")
    write("Final appointments in the database:")
    for appointment in result.final_appointments or []:
        write(
            f"  - {appointment.type_name}, {appointment.when}, {appointment.status} "
            f"({appointment.patient})"
        )
    if not result.final_appointments:
        write("  - none")
    outcome = "all passed" if result.passed else "; ".join(result.failures)
    write(f"Checks: {outcome}. Product events: {', '.join(result.events) or 'none'}.")


def _replay(scenario: Scenario, cassettes: Path, seed: Path) -> tuple[RunResult, str]:
    if not scenario.needs_model:
        note = "no model call: the safety check answers first"
        return run_scenario(scenario, ScriptedModel([]), seed), note
    cassette = Cassette.load(cassettes / f"{scenario.id}.json")
    note = f"{cassette.model}, prompt {revision_note(cassette, prompt_hash())}"
    return replay(scenario, cassette, seed), note


def play(
    scenarios: Sequence[Scenario],
    cassettes: Path,
    seed: Path,
    read: Callable[[str], str],
    write: Callable[[str], None],
    *,
    pause: bool = True,
) -> int:
    """Replay each scenario in turn, pausing for Enter between them. Returns 0 if all pass."""
    passed = number = 0
    write(INTRO)
    for number, scenario in enumerate(scenarios, start=1):
        result, note = _replay(scenario, cassettes, seed)
        header = "\n".join(
            [
                f"[{number}/{len(scenarios)}] {scenario.id}",
                _hanging(f"Proves: {scenario.title} ({', '.join(scenario.requirements)})"),
                _hanging(f"Recording: {note}"),
            ]
        )
        _show(result, header, write)
        passed += result.passed
        if pause and number < len(scenarios):
            try:
                read("\nPress Enter for the next scenario (Ctrl-D to stop)... ")
            except EOFError:
                write("\nStopped.")
                break
    write(f"\n{RULE}\nReplayed {number} scenario(s); {passed} passed their checks.")
    write("No model was called.")
    return 0 if passed == number else 1


INTRO = (
    "Riverbend demo: the patient's lines and the agent's replies are recorded from real runs; "
    "the tool calls,\nAPI, rules and database are live in this process. The API hands out the "
    "confirmation codes and handoff\nreferences the recorded replies quote, so a tool result "
    "and the reply that repeats it agree."
)

DEMO_NOTE = (
    "frozen at Monday 7 December 2026, 07:00 clinic time, so docs/DEMO.md gives the same results "
    "every time"
)


def build_demo_app(db_path: Path, seed: Path) -> FastAPI:
    """The real API on a brand new database (any earlier demo database is removed first)."""
    for leftover in (db_path, *(db_path.with_name(db_path.name + s) for s in ("-wal", "-shm"))):
        leftover.unlink(missing_ok=True)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return create_app(
        db_url=file_url(db_path),
        clock=FixedClock(SIMULATED_NOW),
        settings=Settings(),
        seed_path=seed,
    )


def serve_demo_api(
    db_path: Path, seed: Path, port: int, write: Callable[[str], None] = _flushed
) -> None:  # pragma: no cover - blocks serving requests until Ctrl-C
    app = build_demo_app(db_path, seed)
    write(
        "\n".join(
            [
                "Riverbend demo API",
                f"  Docs page : http://127.0.0.1:{port}/docs",
                f"  Clock     : {DEMO_NOTE}",
                f"  Database  : {db_path} (recreated just now, empty)",
                f"  Session id: type {DEMO_SESSION} in every X-Session-Id box (docs/DEMO.md)",
                "  Stop      : Ctrl-C",
                "",
            ]
        )
    )
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
