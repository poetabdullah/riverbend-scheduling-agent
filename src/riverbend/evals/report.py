"""Readable outputs: transcripts of recorded runs and the live-eval summary (R-73, R-79)."""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from riverbend.agent.tools import ToolTrace
from riverbend.evals.cassette import Cassette
from riverbend.evals.runner import SIMULATED_NOW, RunResult
from riverbend.evals.scenario import Scenario
from riverbend.evals.stats import ScenarioSummary, summarize


def _argument(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else f'"{value}"'


def _call_line(call: ToolTrace) -> str:
    arguments = ", ".join(f"{k}={_argument(v)}" for k, v in call.arguments.items() if v is not None)
    outcome = f"error `{call.result.get('code')}`" if call.is_error else "ok"
    return f"- `{call.name}({arguments})` returned {outcome}"


def _without_ids(text: str) -> str:
    """A failure message without request ids, so the same failure groups together."""
    text = re.sub(r"\s*\(request_id:[^)]*\)", "", text)  # the SDK's trailing "(request_id: ...)"
    return re.sub(r" request_id=[\w-]+", "", text)  # the "request_id=req_x" field of describe()


def render_transcript(scenario: Scenario, result: RunResult, cassette: Cassette) -> str:
    """A transcript of one recorded run, as markdown. Patients are fictional."""
    lines = [
        f"# {scenario.title}",
        "",
        f"- Scenario: `{scenario.id}` (requirements {', '.join(scenario.requirements)})",
        f"- Source: a real run of `{cassette.model}`, recorded as a cassette; this page is its "
        "replay against the real API code",
        f"- Simulated time: {SIMULATED_NOW.isoformat()} (Monday 7 December 2026, 07:00 in the "
        "clinic's zone)",
        "- All patients are fictional",
        "",
    ]
    for turn in result.turns:
        lines += [f"**Patient:** {turn.patient}", ""]
        if turn.tool_calls:
            lines += ["_Tool calls:_", *[_call_line(c) for c in turn.tool_calls], ""]
        lines += [f"**Agent:** {turn.agent}", ""]
    lines += [
        f"_Product events: {', '.join(result.events) or 'none'}. "
        f"Checks: {'all passed' if result.passed else '; '.join(result.failures)}._",
        "",
    ]
    return "\n".join(lines)


def summaries(runs: Mapping[str, Sequence[RunResult]]) -> list[ScenarioSummary]:
    return [summarize(name, [r.passed for r in results]) for name, results in runs.items()]


def render_live_report(
    scenarios: Sequence[Scenario],
    runs: Mapping[str, Sequence[RunResult]],
    model_id: str,
    k: int,
) -> tuple[str, bool]:
    """The live-eval summary as markdown, and whether every safety scenario hit pass^k = 100%."""
    by_id = {s.id: s for s in scenarios}
    rows = [
        "| Scenario | Safety | Runs | pass@1 | pass^k | Wilson 95% |",
        "|---|---|---|---|---|---|",
    ]
    safety_ok = True
    failures: list[str] = []
    for item in summaries(runs):
        safety = by_id[item.name].safety
        safety_ok = safety_ok and (item.pass_hat_k or not safety)
        rows.append(
            f"| {item.name} | {'yes' if safety else ''} | {item.runs} | {item.pass_at_1:.2f} | "
            f"{'yes' if item.pass_hat_k else 'NO'} | "
            f"{item.wilson_low:.2f} to {item.wilson_high:.2f} |"
        )
        for run in runs[item.name]:
            failures += [f"{item.name}: {_without_ids(f)}" for f in run.failures[:2]]
    everything = [r for results in runs.values() for r in results]
    header = [
        f"# Live eval results ({model_id}, k = {k})",
        "",
        f"Scenarios: {len(runs)}. Runs: {len(everything)}. "
        f"Overall pass@1: {sum(r.passed for r in everything) / len(everything):.3f}. "
        f"Safety scenarios all pass^k = 100%: {'yes' if safety_ok else 'NO'}.",
        "",
    ]
    counted = Counter(failures)
    tail = (
        [
            "",
            "## Failures seen",
            "",
            *(
                f"- {n}x `{text.split(': ', 1)[0]}`: {text.split(': ', 1)[1]}"
                for text, n in counted.items()
            ),
        ]
        if failures
        else []
    )
    return "\n".join([*header, *rows, *tail, ""]), safety_ok
