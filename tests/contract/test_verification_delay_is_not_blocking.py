"""The delay applied to unverified lookups under attack must not hold a server thread (R-107).

A synchronous sleep would tie up one of the server's worker threads (about 40) per waiting
request, so enough slowed lookups would stall every route. The delay is awaited instead, so a
hundred requests can wait while another route answers at once.
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import anyio
import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient
from starlette.concurrency import run_in_threadpool

from riverbend.api.app import create_app
from riverbend.api.errors import ApiError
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


def slowed_app(tmp_path: Path, hold: Callable[[float], Awaitable[None]], limit: int = 2) -> Any:
    return create_app(
        db_url=file_url(tmp_path / "clinic.db"),
        clock=FixedClock(NOW),
        settings=Settings(global_failures_per_minute=1, session_attempt_limit=limit),
        seed_path=SEED,
        sleep=hold,
    )


async def two_failures(client: httpx.AsyncClient, prefix: str) -> None:
    """Two failed lookups put the clinic over its limit of one a minute: later ones are delayed."""
    for starter in (f"{prefix}-0000-aa", f"{prefix}-0000-bb"):
        await client.post("/appointment-lookup", json=BAD, headers={"X-Session-Id": starter})


BAD: dict[str, Any] = {"code": "NOPE2345"}


async def wrong_guesses_allowed(client: httpx.AsyncClient, session: str) -> int:
    """How many wrong guesses this session may still make before it is refused. This is what a
    leaked reservation would take away, so it is how the leak tests look for one."""
    allowed = 0
    for _ in range(6):
        answer = await client.post(
            "/appointment-lookup", json=BAD, headers={"X-Session-Id": session}
        )
        if answer.status_code == 429:
            assert answer.json()["code"] == "session_blocked"
            break
        assert answer.status_code == 404
        allowed += 1
    return allowed


async def test_a_lookup_cancelled_while_it_waits_gives_its_attempt_back(tmp_path: Path) -> None:
    """If the caller goes away during the delay, the reserved attempt is released: a client that
    keeps disconnecting must not use up a real session's limit. No timers: the test waits for the
    delay to begin, checks the attempt is held, then cancels."""
    waiting = anyio.Event()
    never = anyio.Event()

    async def hold(seconds: float) -> None:
        if seconds > 0:
            waiting.set()
            await never.wait()

    app = slowed_app(tmp_path, hold)
    tracker = app.state.service.attempts
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://clinic.test"
        ) as client:
            await two_failures(client, "abandoner")
            for _ in range(3):  # three leaked reservations would use up a limit of 2
                waiting = anyio.Event()
                async with anyio.create_task_group() as group:

                    async def walk() -> None:
                        await client.post(
                            "/appointment-lookup",
                            json=BAD,
                            headers={"X-Session-Id": "walker-0000-aa"},
                        )

                    group.start_soon(walk)
                    with anyio.fail_after(10):
                        await waiting.wait()  # the delay has begun
                    assert tracker._in_flight["walker-0000-aa"] == 1  # the attempt is held
                    group.cancel_scope.cancel()
            never.set()  # nothing waits any more: the checks below are answered at once
            # Three cancelled lookups would have used up a limit of 2 had they leaked, or counted.
            assert await wrong_guesses_allowed(client, "walker-0000-aa") == 2
    finally:
        app.state.engine.dispose()


async def test_a_lookup_that_fails_before_its_worker_thread_starts_gives_its_attempt_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A request can be cancelled, or the worker pool unavailable, after the delay and before the
    database work begins; the reservation must not stay behind (it would block a real session)."""

    async def no_delay(_seconds: float) -> None:
        return None

    async def no_worker(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("no worker thread could be started")

    app = slowed_app(tmp_path, no_delay)
    monkeypatch.setattr("riverbend.api.app.run_in_threadpool", no_worker)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://clinic.test"
        ) as client:
            for _ in range(3):  # three leaked reservations would block a session limited to 2
                with pytest.raises(RuntimeError, match="no worker thread"):
                    await client.post(
                        "/appointment-lookup", json=BAD, headers={"X-Session-Id": "walker-0000-aa"}
                    )
            monkeypatch.undo()  # the worker pool works again
            assert await wrong_guesses_allowed(client, "walker-0000-aa") == 2
    finally:
        app.state.engine.dispose()


def failures_allowed(service: Any, session: str) -> int:
    """How many failed lookups the session can still make before the API refuses it, found by
    making them: a reservation that leaked, or a failure counted twice, shows up as fewer."""
    allowed, refusals = 0, []
    for _ in range(6):
        try:
            attempt = service.begin_lookup(session)
        except ApiError as refused:
            refusals.append(refused.body.code)
            break
        attempt.release(failed=True)
        allowed += 1
    assert refusals == ["session_blocked"]  # it stopped because the session was used up
    return allowed


def test_releasing_an_attempt_twice_counts_it_once(tmp_path: Path) -> None:
    app = slowed_app(tmp_path, lambda _s: asyncio.sleep(0), limit=3)
    service = app.state.service
    try:
        failed = service.begin_lookup("twice-0000-aa")
        failed.release(failed=True)
        failed.release(failed=False)  # the route's cancellation handler, after the lookup settled
        failed.release(failed=True)
        # One failure counted, not three: two more are allowed before the limit of three.
        assert failures_allowed(service, "twice-0000-aa") == 2

        gave_back = service.begin_lookup("once-0000-aa")
        gave_back.release(failed=False)
        gave_back.release(failed=True)  # too late to count, and not a negative reservation
        assert failures_allowed(service, "once-0000-aa") == 3  # the full limit
    finally:
        app.state.engine.dispose()


def test_a_reservation_is_given_back_if_working_out_the_delay_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = slowed_app(tmp_path, lambda _s: asyncio.sleep(0))
    service, tracker = app.state.service, app.state.service.attempts

    def broken(*, verified: bool) -> float:
        raise RuntimeError("clock unavailable")

    monkeypatch.setattr(tracker, "delay_seconds", broken)
    try:
        for _ in range(3):  # three of these would use up a limit of two, if they leaked or counted
            with pytest.raises(RuntimeError, match="clock unavailable"):
                service.begin_lookup("early-0000-aa")
        monkeypatch.undo()
        assert failures_allowed(service, "early-0000-aa") == 2
    finally:
        app.state.engine.dispose()


def test_the_database_work_of_a_lookup_runs_in_a_worker_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The delay is awaited; the database work must not run on the event loop either."""
    app = slowed_app(tmp_path, lambda _s: asyncio.sleep(0))
    service = app.state.service
    offloaded: list[Any] = []
    real = run_in_threadpool

    async def spy(function: Any, *args: Any, **kwargs: Any) -> Any:
        offloaded.append(function)
        return await real(function, *args, **kwargs)

    monkeypatch.setattr("riverbend.api.app.run_in_threadpool", spy)
    try:
        client = TestClient(app)
        answer = client.post(
            "/appointment-lookup", json=BAD, headers={"X-Session-Id": "thread-0000-aa"}
        )
        assert answer.status_code == 404
        assert offloaded == [service.finish_lookup]
    finally:
        app.state.engine.dispose()


def test_the_production_default_delay_is_the_real_async_sleep_and_lookups_work_with_it(
    tmp_path: Path,
) -> None:
    """Every other test injects its own sleep; this one builds the app the normal way."""
    assert inspect.signature(create_app).parameters["sleep"].default is asyncio.sleep
    app = create_app(
        db_url=file_url(tmp_path / "default.db"), clock=FixedClock(NOW), seed_path=SEED
    )
    try:
        client = TestClient(app)
        slot = client.get(
            "/availability",
            params={"type": "lab-work", "from": "2026-12-08", "to": "2026-12-08", "limit": 1},
        ).json()["slots"][0]
        booked = client.post(
            "/appointments",
            json={
                "type": "lab-work",
                "start": slot["start"],
                "name": "Alex Doe",
                "date_of_birth": "1990-01-02",
            },
            headers={"X-Session-Id": "default-0000-aa"},
        )
        code = booked.json()["code"]
        wrong = client.post(
            "/appointment-lookup", json=BAD, headers={"X-Session-Id": "default-0000-bb"}
        )
        right = client.post(
            "/appointment-lookup", json={"code": code}, headers={"X-Session-Id": "default-0000-cc"}
        )
        assert (wrong.status_code, right.status_code) == (404, 200)
    finally:
        app.state.engine.dispose()
