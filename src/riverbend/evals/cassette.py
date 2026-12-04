"""Recorded model responses for offline eval replay (no secrets, no network)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


class CassetteExhausted(AssertionError):
    """The agent asked the model for more turns than were recorded."""


@dataclass
class ReplayModel:
    """Returns recorded responses in order; fails loudly when the recording runs out."""

    scenario: str
    responses: list[dict[str, object]]
    _next: int = field(default=0, init=False)

    @classmethod
    def load(cls, path: Path) -> ReplayModel:
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(scenario=str(data["scenario"]), responses=list(data["responses"]))

    def respond(self) -> dict[str, object]:
        if self._next >= len(self.responses):
            raise CassetteExhausted(f"{self.scenario}: no recorded response for turn {self._next}")
        response = self.responses[self._next]
        self._next += 1
        return response
