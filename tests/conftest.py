"""Test-suite guards: the default run is fully offline and never reaches a live model."""

import pytest


@pytest.fixture(autouse=True)
def _no_live_model(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove the API key for non-live tests so an accidental real client cannot authenticate."""
    if request.node.get_closest_marker("live") is None:
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
