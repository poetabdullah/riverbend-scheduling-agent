"""Stub proving the eval layer is wired: replay a recorded cassette; live mode is a manual marker.

Real scenarios and cassettes arrive with the evals PR.
"""

from pathlib import Path

import pytest

from riverbend.evals.cassette import CassetteExhausted, ReplayModel

CASSETTES = Path(__file__).parent / "cassettes"


def test_cassette_replays_in_order_then_fails() -> None:
    model = ReplayModel.load(CASSETTES / "wiring.json")
    assert model.respond()["content"] == "stub response one"
    assert model.respond()["content"] == "stub response two"
    with pytest.raises(CassetteExhausted):
        model.respond()


@pytest.mark.live
def test_live_wiring_stub(eval_runs: int) -> None:
    """Runs only via `make evals-live`; real live scenarios replace this."""
    assert eval_runs >= 1
    pytest.skip("no live scenarios yet")
