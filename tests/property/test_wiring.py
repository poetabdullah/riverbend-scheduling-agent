"""Stubs proving the property layer is wired: one @given test and one RuleBasedStateMachine.

The real invariants (slot grid, capacity, lifecycle) arrive with the domain PR.
"""

from datetime import UTC, datetime, timedelta

from hypothesis import given
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule

from riverbend.clock import FixedClock

instants = st.datetimes(
    min_value=datetime(2026, 1, 1),  # noqa: DTZ001 - naive bounds are required by Hypothesis
    max_value=datetime(2030, 1, 1),  # noqa: DTZ001
    timezones=st.just(UTC),
)


@given(instants)
def test_fixed_clock_is_stable_and_aware(instant: datetime) -> None:
    clock = FixedClock(instant)
    assert clock.now() == clock.now() == instant
    assert clock.now().utcoffset() == timedelta(0)


class CapacityMachine(RuleBasedStateMachine):
    """Toy model: bookings never exceed capacity, whatever the sequence of operations."""

    capacity = 2

    def __init__(self) -> None:
        super().__init__()
        self.booked = 0

    @rule()
    def book(self) -> None:
        if self.booked < self.capacity:
            self.booked += 1

    @rule()
    def cancel(self) -> None:
        if self.booked > 0:
            self.booked -= 1

    @invariant()
    def never_over_capacity(self) -> None:
        assert 0 <= self.booked <= self.capacity


TestCapacityMachine = CapacityMachine.TestCase
