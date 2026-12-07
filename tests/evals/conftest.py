import os
from pathlib import Path

import pytest

from riverbend.evals.catalogue import build_scenarios
from riverbend.evals.runner import load_config
from riverbend.evals.scenario import Scenario


@pytest.fixture
def eval_runs() -> int:
    """Runs per scenario (k); set EVAL_RUNS for live evals."""
    return int(os.environ.get("EVAL_RUNS", "5"))


@pytest.fixture(scope="session")
def scenarios() -> list[Scenario]:
    """The whole catalogue, built once from the seed."""
    return build_scenarios(load_config(Path(__file__).resolve().parents[2] / "data" / "seed.json"))
