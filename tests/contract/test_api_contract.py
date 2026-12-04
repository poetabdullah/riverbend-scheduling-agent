"""Contract layer: in-process ASGI calls, schema fuzzing and the OpenAPI snapshot."""

import json
import os
from pathlib import Path

import schemathesis
from fastapi.testclient import TestClient

from riverbend.api.app import app

SNAPSHOT = Path(__file__).parent / "openapi.snapshot.json"
client = TestClient(app)
schema = schemathesis.openapi.from_asgi("/openapi.json", app)


def test_health_returns_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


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
    case.call_and_validate()
