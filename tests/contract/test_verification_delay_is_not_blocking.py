"""The delay applied to unverified lookups under attack must not hold a server thread (R-107).

A synchronous sleep would tie up one of the server's worker threads (about 40) per waiting
request, so enough slowed lookups would stall every route. The delay is awaited instead, so a
hundred requests can wait while another route answers at once.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import anyio
import httpx2 as httpx
import pytest

from riverbend.api.app import create_app
from riverbend.clock import FixedClock
from riverbend.domain.config import Settings
from riverbend.storage.engine import file_url
from tests.contract.conftest import SEED

pytestmark = pytest.mark.anyio

WAITING = 100  # well over the worker pool of about 40 threads
NOW = datetime.fromisoformat("2026-12-07T14:00:00+00:00")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_a_hundred_delayed_lookups_do_not_stop_other_routes_answering(
    tmp_path: Path,
) -> None:
    release = anyio.Event()
    waiting = 0
    all_waiting = anyio.Event()

    async def hold(seconds: float) -> None:
        nonlocal waiting
        if seconds > 0:
            waiting += 1
            if waiting == WAITING:
                all_waiting.set()
            await release.wait()

    app = create_app(
        db_url=file_url(tmp_path / "clinic.db"),
        clock=FixedClock(NOW),
        settings=Settings(global_failures_per_minute=1, session_attempt_limit=5),
        seed_path=SEED,
        sleep=hold,
    )
    bad: dict[str, Any] = {"code": "NOPE2345"}
    answers: dict[str, int] = {}
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://clinic.test"
        ) as client:
            for starter in ("attacker-first-0000", "attacker-second-000"):
                started = await client.post(
                    "/appointment-lookup", json=bad, headers={"X-Session-Id": starter}
                )
                assert started.status_code == 404  # two failures: over the limit of one a minute

            async def attack(index: int) -> None:
                response = await client.post(
                    "/appointment-lookup",
                    json=bad,
                    headers={"X-Session-Id": f"attacker-{index:04d}-xx"},
                )
                answers[str(index)] = response.status_code

            async with anyio.create_task_group() as group:
                for index in range(WAITING):
                    group.start_soon(attack, index)
                with anyio.fail_after(20):
                    await all_waiting.wait()  # every one of them is now waiting on its delay
                with anyio.fail_after(5):  # and an ordinary route still answers at once
                    types = await client.get("/appointment-types")
                    health = await client.get("/health")
                assert types.status_code == health.status_code == 200
                assert not answers  # none of the delayed lookups has finished
                release.set()
        assert len(answers) == WAITING
        assert set(answers.values()) == {404}  # slowed, then answered like any wrong guess
    finally:
        app.state.engine.dispose()


async def test_a_lookup_abandoned_while_it_waits_gives_its_attempt_back(tmp_path: Path) -> None:
    """If the caller goes away during the delay, the reserved attempt is released: a client that
    keeps disconnecting must not use up a real session's limit."""
    started = anyio.Event()
    never = anyio.Event()

    async def hold(seconds: float) -> None:
        if seconds > 0:
            started.set()
            await never.wait()

    app = create_app(
        db_url=file_url(tmp_path / "clinic.db"),
        clock=FixedClock(NOW),
        settings=Settings(global_failures_per_minute=1, session_attempt_limit=2),
        seed_path=SEED,
        sleep=hold,
    )
    bad: dict[str, Any] = {"code": "NOPE2345"}
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://clinic.test"
        ) as client:
            for starter in ("abandoner-0000-aa", "abandoner-0000-bb"):
                await client.post(
                    "/appointment-lookup", json=bad, headers={"X-Session-Id": starter}
                )  # two failures, so the lookups after them are delayed
            for _ in range(3):  # three abandoned waits would use up a limit of 2 if they leaked
                started = anyio.Event()
                with anyio.move_on_after(0.2):
                    await client.post(
                        "/appointment-lookup", json=bad, headers={"X-Session-Id": "walker-0000-aa"}
                    )
            tracker = app.state.service.attempts
            assert tracker._in_flight.get("walker-0000-aa", 0) == 0  # nothing left reserved
            assert tracker._session_failures.get("walker-0000-aa", 0) == 0  # and none counted
    finally:
        app.state.engine.dispose()
