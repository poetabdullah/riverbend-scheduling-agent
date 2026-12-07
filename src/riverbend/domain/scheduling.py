"""Slot grid, office hours, notice and window, capacity and overlap (R-13 to R-16, R-21, R-103).

`check_slot` is the single rule gate: availability and booking both call it, so they cannot
disagree about what is open.
"""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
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


def clinic_fit_error(config: ClinicConfig, settings: Settings, slot: Slot) -> SlotRuleError | None:
    """Why `slot` does not fit the clinic's hours, closed dates or grid; None if it fits.

    Time-relative rules (past, notice, window) are separate, so a stored appointment can be
    re-checked after the seed changes without being judged against today's clock.
    """
    local_start = slot.start.astimezone(config.zone)
    local_end = slot.end.astimezone(config.zone)
    if local_start.date() in config.closed_dates:
        return ClosedDateError("the clinic is closed on that date")
    hours = config.hours_on(local_start.date())
    if hours is None or local_end.date() != local_start.date():
        return OutsideOfficeHoursError("the clinic is closed at that time")
    if local_start.time() < hours.open or local_end.time() > hours.close:
        return OutsideOfficeHoursError("the slot is outside office hours")
    opening = datetime.combine(local_start.date(), hours.open, tzinfo=config.zone)
    if (slot.start - opening) % timedelta(minutes=settings.grid_minutes) != timedelta(0):
        return OffGridError("slot start is not on the booking grid")
    return None


def _check_time_rules(config: ClinicConfig, settings: Settings, slot: Slot, now: datetime) -> None:
    start = slot.start
    if start < now:
        raise SlotInPastError("slot starts in the past")
    if start < now + timedelta(minutes=settings.min_notice_minutes):
        raise InsufficientNoticeError("slot starts inside the minimum notice period")
    if start > now + timedelta(days=settings.booking_window_days):
        raise BeyondBookingWindowError("slot is beyond the booking window")
    problem = clinic_fit_error(config, settings, slot)
    if problem is not None:
        raise problem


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


class PartOfDay(StrEnum):
    """Clear ranges of local start time (A-15); the lunch hour from 12:00 to 13:00 is in neither."""

    MORNING = "morning"  # before 12:00
    AFTERNOON = "afternoon"  # 13:00 to before 17:00
    EVENING = "evening"  # 17:00 onwards


_PART_OF_DAY_RANGES = {
    PartOfDay.MORNING: (time(0, 0), time(12, 0)),
    PartOfDay.AFTERNOON: (time(13, 0), time(17, 0)),
    PartOfDay.EVENING: (time(17, 0), time.max),
}


@dataclass(frozen=True)
class SlotFilter:
    """Narrowing the agent asks for, so it never receives dozens of slots (A-15)."""

    part_of_day: PartOfDay | None = None
    weekdays: frozenset[str] = frozenset()  # lower-case names, e.g. "tuesday"; empty means any
    after: time | None = None  # local start time at or after
    before: time | None = None  # local start time before
    limit: int = 5
    spread: bool = False  # choose slots spread over days and times, not the earliest ones


def matching_slots(config: ClinicConfig, slots: Sequence[Slot], wanted: SlotFilter) -> list[Slot]:
    """Every slot that matches the filters, in order (all in the hospital's local time)."""
    low, high = time.min, time.max
    if wanted.part_of_day is not None:
        low, high = _PART_OF_DAY_RANGES[wanted.part_of_day]
    if wanted.after is not None:
        low = max(low, wanted.after)
    matches: list[Slot] = []
    for slot in slots:
        local = slot.start.astimezone(config.zone)
        if wanted.weekdays and local.strftime("%A").lower() not in wanted.weekdays:
            continue
        if not low <= local.time() < high:
            continue
        if wanted.before is not None and local.time() >= wanted.before:
            continue
        matches.append(slot)
    return matches


def _evenly(count: int, available: int) -> list[int]:
    """`count` indices spread evenly across `available` positions (first and last included)."""
    if count == 1:
        return [0]
    return [round(i * (available - 1) / (count - 1)) for i in range(count)]


def _spread(config: ClinicConfig, matches: Sequence[Slot], limit: int) -> list[Slot]:
    """Up to `limit` slots on different days and at different times.

    With at least `limit` days, one slot on each of `limit` days spaced across the range, taking
    the start, middle or end of each day in turn. With fewer days, the picks are shared out over
    the days and spaced through each day. Any shortfall is filled with the earliest unused slots.
    """
    days: dict[object, list[Slot]] = {}
    for slot in matches:
        days.setdefault(slot.start.astimezone(config.zone).date(), []).append(slot)
    ordered = list(days.values())
    if len(ordered) >= limit:
        chosen_days = _evenly(limit, len(ordered))
        counts = [1] * limit
    else:
        base, extra = divmod(limit, len(ordered))
        chosen_days = list(range(len(ordered)))
        counts = [base + (1 if i < extra else 0) for i in range(len(ordered))]
    picked: list[Slot] = []
    for rank, (day_index, count) in enumerate(zip(chosen_days, counts, strict=True)):
        day = ordered[day_index]
        count = min(count, len(day))
        if count == 1 and len(ordered) >= limit:
            indices = [round((rank % 3) * (len(day) - 1) / 2)]  # start, middle, end in turn
        else:
            indices = _evenly(count, len(day))
        picked += [day[i] for i in indices]
    for slot in matches:
        if len(picked) >= limit:
            break
        if slot not in picked:
            picked.append(slot)
    return sorted(picked, key=lambda slot: slot.start)


def pick_slots(config: ClinicConfig, matches: Sequence[Slot], wanted: SlotFilter) -> list[Slot]:
    """The slots to offer from the matches: the earliest ones, or a spread over days and times."""
    if not matches:
        return []
    if wanted.spread:
        return _spread(config, matches, wanted.limit)
    return list(matches[: wanted.limit])


def narrow_slots(config: ClinicConfig, slots: Sequence[Slot], wanted: SlotFilter) -> list[Slot]:
    return pick_slots(config, matching_slots(config, slots, wanted), wanted)
