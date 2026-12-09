"""Commands for the live and recorded evals. They are run by hand; CI only replays cassettes.

    python -m riverbend.evals record       [--only ID ...]   real model -> tests/evals/cassettes/
    python -m riverbend.evals transcripts                    cassettes -> transcripts/ (offline)
    python -m riverbend.evals summary                        cassettes -> recorded-run.md (offline)
    python -m riverbend.evals demo         [--only ID ...]   recordings replayed in the terminal
    python -m riverbend.evals demo-api     [--port N]        a fresh demo API; docs at /docs
    python -m riverbend.evals live [--k N] [--workers N] [--only ID ...]   pass@1, pass^k, Wilson

A .env file with ANTHROPIC_API_KEY is read here, as in the CLI. Nothing secret is printed or saved.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic

from riverbend.agent.factory import model_name
from riverbend.agent.model import AnthropicModel, Model
from riverbend.config import load_env
from riverbend.evals.cassette import Cassette
from riverbend.evals.catalogue import build_scenarios
from riverbend.evals.demo import play, serve_demo_api
from riverbend.evals.fingerprint import prompt_hash, revision_note
from riverbend.evals.report import render_live_report, render_recorded_run, render_transcript
from riverbend.evals.runner import RunResult, describe, load_config, record, replay, run_scenario
from riverbend.evals.scenario import TRANSCRIPT, Scenario

ROOT = Path(__file__).resolve().parents[3]
SEED = ROOT / "data" / "seed.json"
CASSETTES = ROOT / "tests" / "evals" / "cassettes"
TRANSCRIPTS = ROOT / "transcripts"
LIVE_DIR = ROOT / "test-results" / "live"
MANIFEST_NAME = "ALLOWED_PREVIOUS_PROMPT.json"


def _select(only: Sequence[str] | None) -> list[Scenario]:
    scenarios = build_scenarios(load_config(SEED))
    if not only:
        return scenarios
    unknown = set(only) - {s.id for s in scenarios}
    if unknown:
        raise SystemExit(f"unknown scenario ids: {sorted(unknown)}")
    return [s for s in scenarios if s.id in only]


def _model(root: Path = ROOT) -> tuple[AnthropicModel, str]:
    report = load_env(root / ".env")
    if not report.has_credentials:
        raise SystemExit(report.explain())
    model_id = model_name(None, os.environ)
    return AnthropicModel(anthropic.Anthropic(), model_id), model_id


def record_scenarios(
    scenarios: Sequence[Scenario], model: Model, model_id: str, directory: Path
) -> int:
    """Record each scenario once. A run with any model error is never saved, and an account
    problem (key, credit, permission) stops the batch at once instead of repeating."""
    directory.mkdir(parents=True, exist_ok=True)
    failed = 0
    for scenario in scenarios:
        result, cassette = record(scenario, model, model_id, SEED)
        if result.account_problem:
            raise SystemExit(f"stopped at {scenario.id}: {result.account_problem}")
        saved = not result.model_errors
        if saved:
            (directory / f"{scenario.id}.json").write_text(cassette.to_json(), encoding="utf-8")
        verdict = "pass" if result.passed else "FAIL"
        note = "" if saved else ", NOT saved because of model errors"
        print(f"{verdict:4} {scenario.id} ({result.model_calls} model calls{note})")
        for problem in result.failures:
            print(f"       - {problem}")
        failed += not result.passed
    print(f"\nrecorded with {model_id}; {failed} scenario(s) failed their checks")
    return 1 if failed else 0


def cmd_record(only: Sequence[str] | None) -> int:  # pragma: no cover - needs a live model
    model, model_id = _model()
    return record_scenarios(_select(only), model, model_id, CASSETTES)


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
        note = revision_note(cassette, prompt_hash())
        page = render_transcript(scenario, result, cassette, note)
        (TRANSCRIPTS / name).write_text(page, encoding="utf-8")
        print(f"wrote transcripts/{name}")
    for stale in sorted(TRANSCRIPTS.glob("*.md")):
        if stale.name == "README.md":
            continue
        if not any(stale.name.endswith(f"{s.id.replace('_', '-')}.md") for s in _select(None)):
            stale.unlink()
    return 0 if written else 1


def cmd_summary() -> int:
    """Offline: write test-results/live/recorded-run.md from the committed cassettes."""
    cassettes = [
        Cassette.load(p) for p in sorted(CASSETTES.glob("*.json")) if p.name != MANIFEST_NAME
    ]
    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    (LIVE_DIR / "recorded-run.md").write_text(
        render_recorded_run(cassettes, prompt_hash()), encoding="utf-8"
    )
    print(f"wrote test-results/live/recorded-run.md from {len(cassettes)} cassettes")
    return 0


def run_live(
    scenarios: Sequence[Scenario], model: Model, k: int, workers: int
) -> tuple[dict[str, list[RunResult]], str | None]:
    """Run every scenario k times. The first account problem stops the batch: runs not yet
    started are skipped, and the problem is returned so no report is written from partial data."""
    stop = threading.Event()
    problems: list[str] = []
    jobs = [(s, run) for s in scenarios for run in range(k)]

    def one(job: tuple[Scenario, int]) -> tuple[str, RunResult] | None:
        scenario, _ = job
        if stop.is_set():
            return None
        result = run_scenario(scenario, model, SEED)
        if result.account_problem:
            problems.append(result.account_problem)
            stop.set()
        return scenario.id, result

    with ThreadPoolExecutor(max_workers=workers) as pool:
        finished = list(pool.map(one, jobs))
    runs: dict[str, list[RunResult]] = {s.id: [] for s in scenarios}
    for item in finished:
        if item is not None:
            runs[item[0]].append(item[1])
    return runs, problems[0] if problems else None


def cmd_live(k: int, workers: int, only: Sequence[str] | None) -> int:  # pragma: no cover - live
    model, model_id = _model()
    scenarios = _select(only)
    runs, problem = run_live(scenarios, model, k, workers)
    if problem:
        raise SystemExit(f"stopped, no report written: {problem}")
    report, safety_ok = render_live_report(scenarios, runs, model_id, k)
    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    (LIVE_DIR / "evals.md").write_text(report, encoding="utf-8")
    (LIVE_DIR / "evals.json").write_text(
        json.dumps({s: [describe(r) for r in rs] for s, rs in runs.items()}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(report)
    return 0 if safety_ok else 1


def cmd_demo(only: Sequence[str] | None, *, pause: bool) -> int:
    scenarios = _select(only)
    return play(scenarios, CASSETTES, SEED, input, print, pause=pause and len(scenarios) > 1)


def cmd_demo_api(port: int) -> int:  # pragma: no cover - serves until interrupted
    serve_demo_api(ROOT / "data" / "demo.db", SEED, port)
    return 0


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
    sub.add_parser("summary")
    demo = sub.add_parser("demo")
    demo.add_argument("--only", nargs="+", metavar="ID")
    demo.add_argument("--no-pause", action="store_true")
    demo_api = sub.add_parser("demo-api")
    demo_api.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    if args.command == "record":
        return cmd_record(args.only)
    if args.command == "transcripts":
        return cmd_transcripts()
    if args.command == "summary":
        return cmd_summary()
    if args.command == "demo":
        return cmd_demo(args.only, pause=not args.no_pause)
    if args.command == "demo-api":
        return cmd_demo_api(args.port)
    return cmd_live(args.k, args.workers, args.only)


if __name__ == "__main__":
    sys.exit(main())
