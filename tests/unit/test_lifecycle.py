"""State machine (R-91, R-94, R-95, R-18, R-21)."""

from collections.abc import Callable
from datetime import datetime, timedelta

import pytest

from riverbend.domain.config import ClinicConfig
from riverbend.domain.errors import (
    AppointmentStartedError,
    InvalidTransitionError,
    TypeChangeError,
)
from riverbend.domain.lifecycle import (
    Event,
    cancel,
    confirm,
    ensure_not_started,
    next_status,
    reschedule,
)
from riverbend.domain.scheduling import slot_for
from riverbend.domain.types import Appointment, Status

MakeAppointment = Callable[..., Appointment]
START = datetime.fromisoformat("2026-12-08T09:00:00-07:00")

ALLOWED = {
    (Status.BOOKED, Event.CONFIRM): Status.CONFIRMED,
    (Status.BOOKED, Event.CANCEL): Status.CANCELLED,
    (Status.CONFIRMED, Event.CANCEL): Status.CANCELLED,
    (Status.BOOKED, Event.RESCHEDULE): Status.BOOKED,
    (Status.CONFIRMED, Event.RESCHEDULE): Status.BOOKED,
}


@pytest.mark.parametrize("status", list(Status))
@pytest.mark.parametrize("event", list(Event))
def test_every_transition_is_allowed_or_a_stable_error(status: Status, event: Event) -> None:
    expected = ALLOWED.get((status, event))
    if expected is None:
        with pytest.raises(InvalidTransitionError) as error:
            next_status(status, event)
        assert error.value.code == "invalid_transition"
    else:
        assert next_status(status, event) is expected


def test_confirm_then_cancel_keeps_the_record(make_appointment: MakeAppointment) -> None:
    appointment = make_appointment(START)
    confirmed = confirm(appointment)
    cancelled = cancel(confirmed)
    assert (confirmed.status, cancelled.status) == (Status.CONFIRMED, Status.CANCELLED)
    assert not cancelled.active
    assert (cancelled.id, cancelled.code, cancelled.slot) == (
        appointment.id,
        appointment.code,
        appointment.slot,
    )


def test_confirming_twice_and_confirming_cancelled_fail(make_appointment: MakeAppointment) -> None:
    confirmed = confirm(make_appointment(START))
    with pytest.raises(InvalidTransitionError):
        confirm(confirmed)
    with pytest.raises(InvalidTransitionError):
        confirm(cancel(confirmed))


def test_reschedule_resets_confirmed_and_keeps_id_and_code(
    clinic: ClinicConfig, make_appointment: MakeAppointment
) -> None:
    confirmed = confirm(make_appointment(START))
    new_slot = slot_for(clinic, confirmed.type_id, START + timedelta(days=1))
    moved = reschedule(confirmed, confirmed.type_id, new_slot)
    assert (moved.status, moved.slot) == (Status.BOOKED, new_slot)
    assert (moved.id, moved.code, moved.patient) == (
        confirmed.id,
        confirmed.code,
        confirmed.patient,
    )


def test_reschedule_cannot_change_the_type(
    clinic: ClinicConfig, make_appointment: MakeAppointment
) -> None:
    appointment = make_appointment(START, type_id=clinic.types[0].id)
    other = clinic.types[1].id
    with pytest.raises(TypeChangeError) as error:
        reschedule(appointment, other, slot_for(clinic, other, START))
    assert error.value.code == "type_change_not_allowed"


def test_cancelled_appointments_cannot_be_rescheduled(
    clinic: ClinicConfig, make_appointment: MakeAppointment
) -> None:
    cancelled = cancel(make_appointment(START))
    with pytest.raises(InvalidTransitionError):
        reschedule(cancelled, cancelled.type_id, cancelled.slot)


def test_started_appointments_cannot_be_changed(make_appointment: MakeAppointment) -> None:
    appointment = make_appointment(START)
    ensure_not_started(appointment, START - timedelta(minutes=1))
    for now in (START, START + timedelta(minutes=5)):
        with pytest.raises(AppointmentStartedError) as error:
            ensure_not_started(appointment, now)
        assert error.value.code == "appointment_in_past"
