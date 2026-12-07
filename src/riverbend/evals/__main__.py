"""Commands for the live and recorded evals. They are run by hand; CI only replays cassettes.

    python -m riverbend.evals record       [--only ID ...]   real model -> tests/evals/cassettes/
    python -m riverbend.evals transcripts                    cassettes -> transcripts/ (offline)
    python -m riverbend.evals live [--k N] [--workers N] [--only ID ...]   pass@1, pass^k, Wilson

A .env file with ANTHROPIC_API_KEY is read here, as in the CLI. Nothing secret is printed or saved.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from riverbend.agent.model import AnthropicModel
from riverbend.cli import model_name
from riverbend.evals.cassette import Cassette
from riverbend.evals.catalogue import build_scenarios
from riverbend.evals.report import render_live_report, render_transcript
from riverbend.evals.runner import RunResult, describe, load_config, record, replay, run_scenario
from riverbend.evals.scenario import TRANSCRIPT, Scenario

ROOT = Path(__file__).resolve().parents[3]
SEED = ROOT / "data" / "seed.json"
CASSETTES = ROOT / "tests" / "evals" / "cassettes"
TRANSCRIPTS = ROOT / "transcripts"
LIVE_DIR = ROOT / "test-results" / "live"


def _select(only: Sequence[str] | None) -> list[Scenario]:
    scenarios = build_scenarios(load_config(SEED))
    if not only:
        return scenarios
    unknown = set(only) - {s.id for s in scenarios}
    if unknown:
        raise SystemExit(f"unknown scenario ids: {sorted(unknown)}")
    return [s for s in scenarios if s.id in only]


def _model() -> tuple[AnthropicModel, str]:  # pragma: no cover - needs a live model
    load_dotenv(ROOT / ".env")
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        raise SystemExit("No model credentials: set ANTHROPIC_API_KEY in .env (see .env.example).")
    model_id = model_name(None, os.environ)
    return AnthropicModel(anthropic.Anthropic(), model_id), model_id


def cmd_record(only: Sequence[str] | None) -> int:  # pragma: no cover - needs a live model
    model, model_id = _model()
    CASSETTES.mkdir(parents=True, exist_ok=True)
    failed = 0
    for scenario in _select(only):
        result, cassette = record(scenario, model, model_id, SEED)
        (CASSETTES / f"{scenario.id}.json").write_text(cassette.to_json(), encoding="utf-8")
        verdict = "pass" if result.passed else "FAIL"
        print(f"{verdict:4} {scenario.id} ({result.model_calls} model calls)")
        for problem in result.failures:
            print(f"       - {problem}")
        failed += not result.passed
    print(f"\nrecorded with {model_id}; {failed} scenario(s) failed their checks")
    return 1 if failed else 0


def cmd_transcripts() -> int:
    TRANSCRIPTS.mkdir(parents=True, exist_ok=True)
    written = 0
    for scenario in _select(None):
        path = CASSETTES / f"{scenario.id}.json"
        if TRANSCRIPT not in scenario.tags or not path.exists():
            continue
        cassette = Cassette.load(path)
        result = replay(scenario, cassette, SEED)
        written += 1
        name = f"{written:02d}-{scenario.id.replace('_', '-')}.md"
        (TRANSCRIPTS / name).write_text(
            render_transcript(scenario, result, cassette), encoding="utf-8"
        )
        print(f"wrote transcripts/{name}")
    for stale in sorted(TRANSCRIPTS.glob("*.md")):
        if stale.name == "README.md":
            continue
        if not any(stale.name.endswith(f"{s.id.replace('_', '-')}.md") for s in _select(None)):
            stale.unlink()
    return 0 if written else 1


def cmd_live(k: int, workers: int, only: Sequence[str] | None) -> int:  # pragma: no cover - live
    model, model_id = _model()
    scenarios = _select(only)
    jobs = [(s, run) for s in scenarios for run in range(k)]

    def one(job: tuple[Scenario, int]) -> tuple[str, RunResult]:
        scenario, _ = job
        return scenario.id, run_scenario(scenario, model, SEED)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        finished = list(pool.map(one, jobs))
    runs: dict[str, list[RunResult]] = {s.id: [] for s in scenarios}
    for scenario_id, result in finished:
        runs[scenario_id].append(result)
    report, safety_ok = render_live_report(scenarios, runs, model_id, k)
    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    (LIVE_DIR / "evals.md").write_text(report, encoding="utf-8")
    (LIVE_DIR / "evals.json").write_text(
        json.dumps({s: [describe(r) for r in rs] for s, rs in runs.items()}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(report)
    return 0 if safety_ok else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m riverbend.evals")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("record", "live"):
        command = sub.add_parser(name)
        command.add_argument("--only", nargs="+", metavar="ID")
        if name == "live":
            command.add_argument("--k", type=int, default=int(os.environ.get("EVAL_RUNS", "5")))
            command.add_argument("--workers", type=int, default=4)
    sub.add_parser("transcripts")
    args = parser.parse_args(argv)
    if args.command == "record":
        return cmd_record(args.only)
    if args.command == "transcripts":
        return cmd_transcripts()
    return cmd_live(args.k, args.workers, args.only)


if __name__ == "__main__":
    sys.exit(main())
