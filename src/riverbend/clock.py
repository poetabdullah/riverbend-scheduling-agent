"""Injectable clock: every read of "now" goes through a Clock so tests control time (R-103)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """Return the current instant as a timezone-aware datetime."""
        ...


class SystemClock:
    """The real clock. Tests replace it with FixedClock; the test suite fails if it is used."""

    def now(self) -> datetime:  # pragma: no cover - real time is blocked in tests by design
        return datetime.now(UTC)


@dataclass(frozen=True)
class FixedClock:
    """A clock frozen at one timezone-aware instant."""

    instant: datetime

    def __post_init__(self) -> None:
        if self.instant.tzinfo is None:
            raise ValueError("FixedClock requires a timezone-aware datetime")

    def now(self) -> datetime:
        return self.instant
