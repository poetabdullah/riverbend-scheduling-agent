"""[015] A prepare (a booking dry run) built a throwaway appointment with a code from the same
source as a real booking, so in a replay it used up the recorded code and the real booking got a
random one. Only a real booking may draw from the source."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

from riverbend.api.app import create_app
from riverbend.clock import FixedClock
from riverbend.domain.config import Settings
from riverbend.domain.verification import new_confirmation_code
from riverbend.evals.issued import ValueSource
from riverbend.storage.engine import MEMORY_URL

SEED = Path(__file__).resolve().parents[2] / "data" / "seed.json"
NOW = datetime.fromisoformat("2026-12-07T14:00:00+00:00")


async def no_sleep(_seconds: float) -> None:
    """Nothing here is slowed."""


def test_a_prepare_leaves_the_recorded_code_for_the_real_booking() -> None:
    codes = ValueSource(new_confirmation_code)
    codes.load(["2MMBH5NQ"])
    app = create_app(
        db_url=MEMORY_URL,
        clock=FixedClock(NOW),
        settings=Settings(),
        seed_path=SEED,
        sleep=no_sleep,
        code_source=codes,
    )
    try:
        client = TestClient(app)
        slot = client.get(
            "/availability",
            params={"type": "lab-work", "from": "2026-12-08", "to": "2026-12-08", "limit": 1},
        ).json()["slots"][0]
        body = {
            "type": "lab-work",
            "start": slot["start"],
            "name": "Alex Doe",
            "date_of_birth": "1990-01-02",
        }
        headers = {"X-Session-Id": "regression-session-15"}
        prepared = client.post(
            "/appointments", json=body, headers=headers, params={"dry_run": True}
        )
        assert prepared.json()["code"] is None
        booked = client.post("/appointments", json=body, headers=headers)
        assert booked.json()["code"] == "2MMBH5NQ"  # not a random code
    finally:
        app.state.engine.dispose()
