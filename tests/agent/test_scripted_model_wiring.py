"""Stub proving the agent layer is wired: a scripted model replays a fixed tool-call sequence.

Replaced by real agent tests in the agent PR; kept deliberately tiny.
"""

from dataclasses import dataclass, field

import pytest


@dataclass
class ScriptedModel:
    turns: list[dict[str, object]]
    calls: list[dict[str, object]] = field(default_factory=list)

    def next(self) -> dict[str, object]:
        if not self.turns:
            raise AssertionError("scripted model exhausted: the agent made an unexpected call")
        turn = self.turns.pop(0)
        self.calls.append(turn)
        return turn


def test_scripted_model_replays_in_order() -> None:
    model = ScriptedModel([{"tool": "availability"}, {"tool": "prepare_booking"}])
    assert model.next()["tool"] == "availability"
    assert model.next()["tool"] == "prepare_booking"
    assert [c["tool"] for c in model.calls] == ["availability", "prepare_booking"]


def test_scripted_model_fails_when_exhausted() -> None:
    with pytest.raises(AssertionError, match="exhausted"):
        ScriptedModel([]).next()
