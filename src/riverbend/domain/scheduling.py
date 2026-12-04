"""Slot grid, office hours, notice and window, capacity and overlap (R-13 to R-16, R-21, R-103).

`check_slot` is the single rule gate: availability and booking both call it, so they cannot
disagree about what is open.
"""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import suppress
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from riverbend.domain.config import ClinicConfig, Settings
from riverbend.domain.errors import (
    BeyondBookingWindowError,
    ClosedDateError,
    InsufficientNoticeError,
    OffGridError,
    OutsideOfficeHoursError,
    SlotInPastError,
    SlotRuleError,
    SlotUnavailableError,
)
from riverbend.domain.types import Appointment, PatientIdentity, Slot


def slot_for(config: ClinicConfig, type_id: str, start: datetime) -> Slot:
    """The slot an appointment of this type occupies. Slots hold UTC instants, so the duration is
    real elapsed time even when a DST change falls inside it."""
    minutes = config.type_by_id(type_id).duration_minutes
    return Slot(start=start, end=start.astimezone(UTC) + timedelta(minutes=minutes))


def at_capacity(
    appointments: Sequence[Appointment], slot: Slot, capacity: int, exclude_id: UUID | None
) -> bool:
    """True if adding `slot` would put more than `capacity` active appointments at any instant.

    Concurrency inside the slot peaks at the slot's start or at some overlapping start, so those
    are the only instants to test. Types and durations may differ, so this is overlap, not
    equal-start-time.
    """
    overlapping = [
        a for a in appointments if a.active and a.id != exclude_id and a.slot.overlaps(slot)
    ]
    instants = {slot.start} | {a.slot.start for a in overlapping if a.slot.start > slot.start}
    return any(
        1 + sum(1 for a in overlapping if a.slot.start <= instant < a.slot.end) > capacity
        for instant in instants
    )


def _check_time_rules(config: ClinicConfig, settings: Settings, slot: Slot, now: datetime) -> None:
    start = slot.start
    if start < now:
        raise SlotInPastError("slot starts in the past")
    if start < now + timedelta(minutes=settings.min_notice_minutes):
        raise InsufficientNoticeError("slot starts inside the minimum notice period")
    if start > now + timedelta(days=settings.booking_window_days):
        raise BeyondBookingWindowError("slot is beyond the booking window")
    local_start = start.astimezone(config.zone)
    local_end = slot.end.astimezone(config.zone)
    if local_start.date() in config.closed_dates:
        raise ClosedDateError("the clinic is closed on that date")
    hours = config.hours_on(local_start.date())
    if hours is None or local_end.date() != local_start.date():
        raise OutsideOfficeHoursError("the clinic is closed at that time")
    if local_start.time() < hours.open or local_end.time() > hours.close:
        raise OutsideOfficeHoursError("the slot is outside office hours")
    opening = datetime.combine(local_start.date(), hours.open, tzinfo=config.zone)
    if (start - opening) % timedelta(minutes=settings.grid_minutes) != timedelta(0):
        raise OffGridError("slot start is not on the booking grid")


def check_slot(
    config: ClinicConfig,
    settings: Settings,
    type_id: str,
    start: datetime,
    now: datetime,
    appointments: Sequence[Appointment],
    *,
    patient: PatientIdentity | None = None,
    exclude_id: UUID | None = None,
) -> Slot:
    """Return the slot for `start`, or raise the SlotRuleError that rejects it.

    `exclude_id` is the appointment being rescheduled: it never conflicts with itself (R-21).
    A patient overlap raises the same error as a full slot so booking reveals nothing about
    existing records (R-14).
    """
    slot = slot_for(config, type_id, start)
    _check_time_rules(config, settings, slot, now)
    if at_capacity(appointments, slot, settings.slot_capacity, exclude_id):
        raise SlotUnavailableError("slot is full")
    if patient is not None and any(
        a.active and a.id != exclude_id and a.patient.key == patient.key and a.slot.overlaps(slot)
        for a in appointments
    ):
        raise SlotUnavailableError("slot is full")
    return slot


def open_slots(
    config: ClinicConfig,
    settings: Settings,
    type_id: str,
    from_date: date,
    to_date: date,
    now: datetime,
    appointments: Sequence[Appointment],
) -> list[Slot]:
    """Open slots of one type in [from_date, to_date], on the grid anchored to each day's opening.

    The scan is clamped to the booking window, so an enormous range costs no more than the window.
    """
    zone = config.zone
    today = now.astimezone(zone).date()
    first = max(from_date, today)
    last = min(to_date, today + timedelta(days=settings.booking_window_days))
    found: list[Slot] = []
    day = first
    while day <= last:
        found.extend(_open_slots_on(config, settings, type_id, day, now, appointments))
        day += timedelta(days=1)
    return found


def _open_slots_on(
    config: ClinicConfig,
    settings: Settings,
    type_id: str,
    day: date,
    now: datetime,
    appointments: Sequence[Appointment],
) -> list[Slot]:
    hours = config.hours_on(day)
    if hours is None:
        return []
    opening = datetime.combine(day, hours.open, tzinfo=config.zone)
    closing = datetime.combine(day, hours.close, tzinfo=config.zone)
    slots: list[Slot] = []
    start = opening
    while start < closing:
        with suppress(SlotRuleError):
            slots.append(check_slot(config, settings, type_id, start, now, appointments))
        start = (start.astimezone(UTC) + timedelta(minutes=settings.grid_minutes)).astimezone(
            config.zone
        )
    return slots
