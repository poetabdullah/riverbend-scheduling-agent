"""Suite-wide guards: layers by directory, offline by default, no real clock, no live model."""

import os
import re
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from uuid import uuid4

import pytest

from riverbend.clock import SystemClock
from riverbend.domain.config import ClinicConfig, load_seed
from riverbend.domain.scheduling import slot_for
from riverbend.domain.types import Appointment, PatientIdentity, Status
from riverbend.domain.verification import new_confirmation_code

TESTS_DIR = Path(__file__).resolve().parent
LAYERS = {
    "unit": "unit",
    "property": "property",
    "contract": "contract",
    "agent": "agent",
    "evals": "eval",
    "smoke": "smoke",
    "regression": "regression",
    "voice": "voice",
}
SOCKET_LAYERS = {"smoke"}  # everything else is offline; `live` tests enable sockets too
# junit.xml is one line, and detect-secrets drops a keyword hit when an `_id` appears earlier in
# that line, so a test id holding a key flags or passes by the (random) order of the tests.
CREDENTIAL_SHAPE = re.compile(r"sk-ant-[A-Za-z0-9_-]+")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Tag each test with its layer marker from its directory under tests/, and gate live tests.

    The layer comes from the path relative to tests/, so a checkout under a directory that is
    itself named `agent` or `smoke` cannot mis-tag anything. A test outside a layer directory is
    an error, so no test can silently skip every `-m` selection.
    """
    live_enabled = os.environ.get("RIVERBEND_LIVE") == "1"
    models_enabled = os.environ.get("RIVERBEND_VOICE_MODELS_TEST") == "1"
    for item in items:
        if CREDENTIAL_SHAPE.search(item.nodeid):
            raise pytest.UsageError(
                f"{item.nodeid}: a test id must not contain a credential-shaped value; give the "
                "parametrize cases `ids=` (the id lands in test-results/junit.xml, R-76)"
            )
        relative = Path(str(item.fspath)).relative_to(TESTS_DIR)
        layer = LAYERS.get(relative.parts[0]) if len(relative.parts) > 1 else None
        if layer is None:
            raise pytest.UsageError(
                f"{item.nodeid}: tests must live in a layer directory under tests/"
            )
        item.add_marker(getattr(pytest.mark, layer))
        is_live = item.get_closest_marker("live") is not None
        if layer in SOCKET_LAYERS or is_live:
            item.add_marker(pytest.mark.enable_socket)
        if item.get_closest_marker("voice_models") is not None and not models_enabled:
            item.add_marker(
                pytest.mark.skip(reason="needs the speech models: make voice-models-test")
            )
        if is_live and not live_enabled:
            item.add_marker(
                pytest.mark.skip(reason="live tests need RIVERBEND_LIVE=1 (make evals-live)")
            )


@pytest.fixture(autouse=True)
def _no_live_model(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove model credentials for non-live tests so an accidental real client cannot connect."""
    if request.node.get_closest_marker("live") is None:
        for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL"):
            monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _no_real_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test that reads real time fails; use FixedClock."""

    def fail(self: SystemClock) -> None:
        raise AssertionError("real clock used in a test; inject FixedClock instead")

    monkeypatch.setattr(SystemClock, "now", fail)


@pytest.fixture(scope="session")
def clinic() -> ClinicConfig:
    """The seed, loaded once; tests derive hours, zone and types from it, never restate them."""
    return load_seed(TESTS_DIR.parent / "data" / "seed.json")


@pytest.fixture(scope="session")
def make_appointment(clinic: ClinicConfig) -> Callable[..., Appointment]:
    """Factory for appointments with sensible defaults; override any field by keyword."""

    def build(
        start: datetime,
        *,
        type_id: str | None = None,
        name: str = "Alex Doe",
        dob: date = date(1990, 1, 2),
        status: Status = Status.BOOKED,
        code: str | None = None,
    ) -> Appointment:
        type_id = type_id or clinic.types[0].id
        return Appointment(
            id=uuid4(),
            code=code or new_confirmation_code(),
            type_id=type_id,
            slot=slot_for(clinic, type_id, start),
            patient=PatientIdentity(name=name, date_of_birth=dob),
            status=status,
        )

    return build
