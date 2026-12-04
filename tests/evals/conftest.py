import os

import pytest


@pytest.fixture
def eval_runs() -> int:
    """Runs per scenario (k); set EVAL_RUNS for live evals."""
    return int(os.environ.get("EVAL_RUNS", "5"))
