"""Fixtures for the API contract layer: in-memory database, injectable clock, no real sleeps."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from riverbend.api.app import create_app
from riverbend.domain.config import ClinicConfig, Settings
from riverbend.storage.engine import MEMORY_URL

SEED = Path(__file__).resolve().parents[2] / "data" / "seed.json"
# A Monday at 07:00 local (before opening), in the seed's zone (UTC-7 in December).
START_OF_WEEK = datetime.fromisoformat("2026-12-07T14:00:00+00:00")


class MutableClock:
    def __init__(self, instant: datetime) -> None:
        self.instant = instant

    def now(self) -> datetime:
        return self.instant

    def advance(self, **delta: float) -> None:
        self.instant += timedelta(**delta)


@dataclass
class Api:
    """A test client plus the helpers every contract test needs."""

    client: TestClient
    app: FastAPI
    clock: MutableClock
    clinic: ClinicConfig
    sleeps: list[float] = field(default_factory=list)

    def headers(self, session: str, key: str | None = None) -> dict[str, str]:
        out = {"X-Session-Id": session}
        if key is not None:
            out["Idempotency-Key"] = key
        return out

    def slots(self, type_id: str, limit: int = 5, **params: Any) -> list[dict[str, Any]]:
        day = self.clock.now().astimezone(self.clinic.zone).date()
        query = {"type": type_id, "from": str(day), "to": str(day + timedelta(days=14)), **params}
        response = self.client.get("/availability", params={"limit": limit, **query})
        assert response.status_code == 200, response.text
        return list(response.json()["slots"])

    def book(
        self,
        session: str,
        start: str,
        type_id: str,
        name: str = "Alex Doe",
        dob: str = "1990-01-02",
        **params: Any,
    ) -> Any:
        body = {"type": type_id, "start": start, "name": name, "date_of_birth": dob}
        return self.client.post(
            "/appointments", json=body, headers=self.headers(session), params=params
        )


@pytest.fixture
def make_api(clinic: ClinicConfig) -> Iterator[Callable[..., Api]]:
    built: list[Api] = []

    def build(settings: Settings | None = None, db_url: str = MEMORY_URL, seed: Path = SEED) -> Api:
        clock = MutableClock(START_OF_WEEK)
        sleeps: list[float] = []

        async def record_sleep(seconds: float) -> None:
            sleeps.append(seconds)

        app = create_app(
            db_url=db_url, clock=clock, settings=settings or Settings(), seed_path=seed,
            sleep=record_sleep,
        )  # fmt: skip
        api = Api(TestClient(app), app, clock, clinic, sleeps)
        built.append(api)
        return api

    yield build
    for api in built:
        api.app.state.engine.dispose()


@pytest.fixture
def api(make_api: Callable[..., Api]) -> Api:
    return make_api()
