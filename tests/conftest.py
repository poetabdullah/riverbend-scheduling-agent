"""Suite-wide guards: layers by directory, offline by default, no real clock, no live model."""

from pathlib import Path

import pytest

from riverbend.clock import SystemClock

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
    """Tag each test with its layer marker from its directory, and open sockets where allowed."""
    for item in items:
        parts = Path(str(item.fspath)).parts
        layer = next((LAYERS[p] for p in parts if p in LAYERS), None)
        if layer is not None:
            item.add_marker(getattr(pytest.mark, layer))
        if layer in SOCKET_LAYERS or item.get_closest_marker("live") is not None:
            item.add_marker(pytest.mark.enable_socket)


@pytest.fixture(autouse=True)
def _no_live_model(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove the API key for non-live tests so an accidental real client cannot authenticate."""
    if request.node.get_closest_marker("live") is None:
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


@pytest.fixture(autouse=True)
def _no_real_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test that reads real time fails; use FixedClock."""

    def fail(self: SystemClock) -> None:
        raise AssertionError("real clock used in a test; inject FixedClock instead")

    monkeypatch.setattr(SystemClock, "now", fail)
