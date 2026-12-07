"""Regression for [011]: creating several apps at once crashed in the migration step.

Alembic's environment uses module-level state, so two threads migrating at the same time corrupted
each other ("no more rows available"). The live evals start four apps in parallel and hit it.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from riverbend.api.app import create_app
from riverbend.clock import FixedClock
from riverbend.storage.engine import MEMORY_URL

SEED = Path(__file__).resolve().parents[2] / "data" / "seed.json"
CLOCK = FixedClock(datetime.fromisoformat("2026-12-07T14:00:00+00:00"))


async def no_sleep(_seconds: float) -> None:
    """Starting the app never waits; the sleep is only passed to satisfy the signature."""


def start_app(_: int) -> int:
    app = create_app(db_url=MEMORY_URL, clock=CLOCK, seed_path=SEED, sleep=no_sleep)
    try:
        return len(app.state.service.types())
    finally:
        app.state.engine.dispose()


def test_many_apps_can_start_at_the_same_time() -> None:
    with ThreadPoolExecutor(max_workers=8) as pool:
        counts = list(pool.map(start_app, range(32)))
    assert counts == [4] * 32
