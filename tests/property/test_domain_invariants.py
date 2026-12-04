"""Invariants for ANY input: slot rules (R-13 to R-16) and random action sequences (R-14, R-91)."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    invariant,
    precondition,
    rule,
    run_state_machine_as_test,
)

from riverbend.domain.config import Settings, load_seed
from riverbend.domain.errors import DomainError, SlotRuleError
from riverbend.domain.lifecycle import cancel, confirm, reschedule
from riverbend.domain.scheduling import check_slot, open_slots
from riverbend.domain.types import Appointment, PatientIdentity, Status
from riverbend.domain.verification import new_confirmation_code

CLINIC = load_seed(Path(__file__).resolve().parents[2] / "data" / "seed.json")
TYPE_IDS = [t.id for t in CLINIC.types]
# Hypothesis requires naive bounds when it is given a timezone strategy.
LOW = datetime(2026, 12, 1)  # noqa: DTZ001
HIGH = datetime(2027, 12, 1)  # noqa: DTZ001
NOWS = st.datetimes(min_value=LOW, max_value=HIGH, timezones=st.just(UTC))
GRID = timedelta(minutes=15)
PATIENT = PatientIdentity(name="Prop Patient", date_of_birth=date(1990, 1, 1))


@given(
    NOWS, st.sampled_from(TYPE_IDS), st.integers(0, 90), st.integers(0, 14), st.sampled_from([1, 2])
)
def test_every_open_slot_obeys_every_rule(
    now: datetime, type_id: str, offset: int, span: int, capacity: int
) -> None:
    settings = Settings(slot_capacity=capacity)
    start_day = now.astimezone(CLINIC.zone).date() + timedelta(days=offset - 10)
    slots = open_slots(
        CLINIC, settings, type_id, start_day, start_day + timedelta(days=span), now, []
    )
    duration = timedelta(minutes=CLINIC.type_by_id(type_id).duration_minutes)
    for slot in slots:
        local_start, local_end = (
            slot.start.astimezone(CLINIC.zone),
            slot.end.astimezone(CLINIC.zone),
        )
        hours = CLINIC.hours_on(local_start.date())
        assert hours is not None
        assert local_start.date() not in CLINIC.closed_dates
        assert hours.open <= local_start.time()
        assert local_end.time() <= hours.close
        assert local_start.date() == local_end.date()
        assert slot.end - slot.start == duration
        opened = datetime.combine(local_start.date(), hours.open, tzinfo=CLINIC.zone)
        assert (local_start - opened).total_seconds() % GRID.total_seconds() == 0
        assert now + timedelta(minutes=settings.min_notice_minutes) <= slot.start
        assert slot.start <= now + timedelta(days=settings.booking_window_days)


@given(
    NOWS,
    st.sampled_from(TYPE_IDS),
    st.integers(0, 70),
    st.integers(-2, 80),
    st.sampled_from([timedelta(0), timedelta(0), timedelta(seconds=30), timedelta(minutes=7)]),
    st.booleans(),
)
def test_availability_and_booking_agree(
    now: datetime, type_id: str, day_offset: int, step: int, stray: timedelta, busy: bool
) -> None:
    """A start is bookable exactly when it is on the open-slots list (one shared gate).

    Starts are built around the real grid (a day, a multiple of 15 minutes from opening, plus an
    optional stray offset) so most draws land near a boundary, and half have existing bookings.
    """
    settings = Settings()
    day = now.astimezone(CLINIC.zone).date() + timedelta(days=day_offset)
    hours = CLINIC.hours_on(day)
    assume(hours is not None)
    assert hours is not None
    opening = datetime.combine(day, hours.open, tzinfo=CLINIC.zone)
    start = opening + step * GRID + stray
    booked: list[Appointment] = []
    if busy:
        taken = open_slots(CLINIC, settings, type_id, day, day, now, [])
        booked = [
            Appointment(id=uuid4(), code="ABCD2345", type_id=type_id, slot=s, patient=PATIENT)
            for s in taken[::3]
        ]
    listed = {s.start for s in open_slots(CLINIC, settings, type_id, day, day, now, booked)}
    try:
        check_slot(CLINIC, settings, type_id, start, now, booked)
        bookable = True
    except SlotRuleError:
        bookable = False
    assert bookable == (start in listed)


class SchedulingMachine(RuleBasedStateMachine):
    """Random book / reschedule / cancel / confirm sequences never break a rule."""

    capacity = 1

    def __init__(self) -> None:
        super().__init__()
        self.settings = Settings(slot_capacity=self.capacity)
        self.now = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
        self.appointments: dict[str, Appointment] = {}
        self.types_seen: dict[str, str] = {}

    def _all(self) -> list[Appointment]:
        return list(self.appointments.values())

    @staticmethod
    def _patient(index: int) -> PatientIdentity:
        return PatientIdentity(name=f"Patient {index}", date_of_birth=date(1990, 1, 1 + index))

    @rule(type_id=st.sampled_from(TYPE_IDS), patient=st.integers(0, 2), pick=st.integers(0, 400))
    def book(self, type_id: str, patient: int, pick: int) -> None:
        slots = open_slots(
            CLINIC,
            self.settings,
            type_id,
            self.now.date(),
            self.now.date() + timedelta(days=5),
            self.now,
            self._all(),
        )
        assume(slots)
        slot = slots[pick % len(slots)]
        who = self._patient(patient)
        try:
            check_slot(
                CLINIC, self.settings, type_id, slot.start, self.now, self._all(), patient=who
            )
        except SlotRuleError:
            return  # patient already overlaps: rejected, nothing changes
        appointment = Appointment(
            id=uuid4(), code=new_confirmation_code(), type_id=type_id, slot=slot, patient=who
        )
        self.appointments[str(appointment.id)] = appointment
        self.types_seen[str(appointment.id)] = type_id

    @precondition(lambda self: bool(self.appointments))
    @rule(index=st.integers(0, 50), pick=st.integers(0, 400))
    def move(self, index: int, pick: int) -> None:
        current = self._all()[index % len(self.appointments)]
        slots = open_slots(
            CLINIC,
            self.settings,
            current.type_id,
            self.now.date(),
            self.now.date() + timedelta(days=5),
            self.now,
            self._all(),
        )
        assume(slots)
        slot = slots[pick % len(slots)]
        try:
            check_slot(
                CLINIC,
                self.settings,
                current.type_id,
                slot.start,
                self.now,
                self._all(),
                patient=current.patient,
                exclude_id=current.id,
            )
            self.appointments[str(current.id)] = reschedule(current, current.type_id, slot)
        except DomainError:
            return

    @precondition(lambda self: bool(self.appointments))
    @rule(index=st.integers(0, 50), keep_confirmed=st.booleans())
    def cancel_or_confirm(self, index: int, keep_confirmed: bool) -> None:
        current = self._all()[index % len(self.appointments)]
        action = confirm if keep_confirmed else cancel
        try:
            self.appointments[str(current.id)] = action(current)
        except DomainError:
            assert (current.status, action) in {
                (Status.CANCELLED, confirm),
                (Status.CANCELLED, cancel),
                (Status.CONFIRMED, confirm),
            }

    @invariant()
    def never_over_capacity(self) -> None:
        active = [a for a in self._all() if a.active]
        for probe in active:
            concurrent = sum(1 for a in active if a.slot.start <= probe.slot.start < a.slot.end)
            assert concurrent <= self.capacity

    @invariant()
    def patients_never_overlap_themselves(self) -> None:
        active = [a for a in self._all() if a.active]
        for i, first in enumerate(active):
            for second in active[i + 1 :]:
                if first.patient.key == second.patient.key:
                    assert not first.slot.overlaps(second.slot)

    @invariant()
    def types_and_codes_never_change(self) -> None:
        for key, appointment in self.appointments.items():
            assert appointment.type_id == self.types_seen[key]
            assert len(appointment.code) == 8


class SchedulingMachineCapacityTwo(SchedulingMachine):
    capacity = 2


@pytest.mark.parametrize("machine", [SchedulingMachine, SchedulingMachineCapacityTwo])
def test_random_action_sequences_keep_every_invariant(machine: type[RuleBasedStateMachine]) -> None:
    bounded = settings(
        max_examples=min(settings().max_examples, 40), stateful_step_count=10, deadline=None
    )
    run_state_machine_as_test(machine, settings=bounded)
