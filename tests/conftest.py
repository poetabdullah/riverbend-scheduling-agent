"""Suite-wide guards: layers by directory, offline by default, no real clock, no live model."""

import os
from pathlib import Path

import pytest

from riverbend.clock import SystemClock

TESTS_DIR = Path(__file__).resolve().parent
LAYERS = {
    "unit": "unit",
    "property": "property",
    "contract": "contract",
    "agent": "agent",
    "evals": "eval",
    "smoke": "smoke",
    "regression": "regression",
}
SOCKET_LAYERS = {"smoke"}  # everything else is offline; `live` tests enable sockets too


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Tag each test with its layer marker from its directory under tests/, and gate live tests.

    The layer comes from the path relative to tests/, so a checkout under a directory that is
    itself named `agent` or `smoke` cannot mis-tag anything. A test outside a layer directory is
    an error, so no test can silently skip every `-m` selection.
    """
    live_enabled = os.environ.get("RIVERBEND_LIVE") == "1"
    for item in items:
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
