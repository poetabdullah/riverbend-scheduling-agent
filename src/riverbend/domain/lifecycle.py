"""Appointment state machine (R-91, R-94, R-95, R-18, R-21). The one place status changes."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from riverbend.domain.errors import AppointmentStartedError, InvalidTransitionError, TypeChangeError
from riverbend.domain.types import Appointment, Slot, Status


class Event(StrEnum):
    CONFIRM = "confirm"
    CANCEL = "cancel"
    RESCHEDULE = "reschedule"


_TRANSITIONS: dict[tuple[Status, Event], Status] = {
    (Status.BOOKED, Event.CONFIRM): Status.CONFIRMED,
    (Status.BOOKED, Event.CANCEL): Status.CANCELLED,
    (Status.CONFIRMED, Event.CANCEL): Status.CANCELLED,
    # A confirmation is for one specific time, so a new time needs a new confirmation (A-05).
    (Status.BOOKED, Event.RESCHEDULE): Status.BOOKED,
    (Status.CONFIRMED, Event.RESCHEDULE): Status.BOOKED,
}


def next_status(status: Status, event: Event) -> Status:
    try:
        return _TRANSITIONS[(status, event)]
    except KeyError:
        raise InvalidTransitionError(
            f"cannot {event.value} an appointment that is {status}"
        ) from None


def confirm(appointment: Appointment) -> Appointment:
    return appointment.model_copy(update={"status": next_status(appointment.status, Event.CONFIRM)})


def cancel(appointment: Appointment) -> Appointment:
    """Status change only: the record is kept for audit and its slot is free again (R-94)."""
    return appointment.model_copy(update={"status": next_status(appointment.status, Event.CANCEL)})


def reschedule(appointment: Appointment, type_id: str, new_slot: Slot) -> Appointment:
    """Move to `new_slot`. The type must match (R-18); id and code are unchanged (R-95)."""
    status = next_status(appointment.status, Event.RESCHEDULE)
    if type_id != appointment.type_id:
        raise TypeChangeError("rescheduling cannot change the appointment type")
    return appointment.model_copy(update={"slot": new_slot, "status": status})


def ensure_not_started(appointment: Appointment, now: datetime) -> None:
    """Confirm, cancel and reschedule only make sense for an appointment still in the future."""
    if appointment.slot.start <= now:
        raise AppointmentStartedError("the appointment has already started")
