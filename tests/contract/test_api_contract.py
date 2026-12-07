"""Contract layer: schema fuzzing and the OpenAPI snapshot (R-61)."""

import json
import os
from datetime import datetime
from pathlib import Path

import schemathesis
from schemathesis.specs.openapi.checks import positive_data_acceptance

from riverbend.api.app import create_app
from riverbend.clock import FixedClock
from riverbend.domain.config import Settings
from riverbend.storage.engine import MEMORY_URL

SNAPSHOT = Path(__file__).parent / "openapi.snapshot.json"
SEED = Path(__file__).resolve().parents[2] / "data" / "seed.json"


async def no_sleep(_seconds: float) -> None:
    """The verification delay, skipped: the fuzzer sends many failing lookups."""


app = create_app(
    db_url=MEMORY_URL,
    clock=FixedClock(datetime.fromisoformat("2026-12-07T14:00:00+00:00")),
    settings=Settings(),
    seed_path=SEED,
    sleep=no_sleep,
)
schema = schemathesis.openapi.from_asgi("/openapi.json", app)


def test_openapi_matches_snapshot() -> None:
    """Any API change fails until the snapshot is updated deliberately in the same PR.

    Update with: UPDATE_SNAPSHOTS=1 uv run pytest tests/contract -k snapshot -n0
    """
    current = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
    if os.environ.get("UPDATE_SNAPSHOTS") == "1":
        SNAPSHOT.write_text(current, encoding="utf-8")
    assert current == SNAPSHOT.read_text(encoding="utf-8"), (
        "OpenAPI schema changed; if intended, re-run with UPDATE_SNAPSHOTS=1 and commit it"
    )


@schema.parametrize()
def test_schemathesis_fuzz(case: schemathesis.Case) -> None:
    # Appointment types are validated against the seed, not in the schema, so a schema-valid but
    # unknown type is legitimately a 422 (the agent's own tool schema carries the enum).
    case.call_and_validate(excluded_checks=[positive_data_acceptance])
