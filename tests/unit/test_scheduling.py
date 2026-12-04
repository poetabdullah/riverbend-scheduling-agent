"""Slot grid, hours, notice/window, capacity and overlap (R-13 to R-16, R-21, R-71, R-103)."""

from collections.abc import Callable
from datetime import date, datetime, timedelta

import pytest
from pydantic import ValidationError

from riverbend.domain.config import ClinicConfig, Settings
from riverbend.domain.errors import (
    BeyondBookingWindowError,
    ClosedDateError,
    InsufficientNoticeError,
    OffGridError,
    OutsideOfficeHoursError,
    SlotInPastError,
    SlotUnavailableError,
    UnknownAppointmentTypeError,
)
from riverbend.domain.scheduling import at_capacity, check_slot, open_slots, slot_for
from riverbend.domain.types import Appointment, PatientIdentity, Slot, Status

MakeAppointment = Callable[..., Appointment]
DEFAULTS = Settings()


def local(clinic: ClinicConfig, day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=clinic.zone)


def first_open_day(clinic: ClinicConfig, after: date) -> date:
    day = after
    while clinic.hours_on(day) is None:
        day += timedelta(days=1)
    return day


@pytest.fixture
def now(clinic: ClinicConfig) -> datetime:
    return local(clinic, date(2026, 12, 7), 7)  # a Monday morning, before opening


@pytest.fixture
def day(clinic: ClinicConfig, now: datetime) -> date:
    return first_open_day(clinic, now.date() + timedelta(days=1))


def gate(
    clinic: ClinicConfig,
    start: datetime,
    now: datetime,
    appointments: list[Appointment] | None = None,
    *,
    type_id: str | None = None,
    settings: Settings = DEFAULTS,
    **kwargs: object,
) -> Slot:
    return check_slot(
        clinic,
        settings,
        type_id or clinic.types[0].id,
        start,
        now,
        appointments or [],
        **kwargs,  # type: ignore[arg-type]  # forwarded keyword-only options
    )


def test_open_slots_fit_hours_grid_duration_and_notice(clinic: ClinicConfig, now: datetime) -> None:
    for appointment_type in clinic.types:
        slots = open_slots(
            clinic,
            DEFAULTS,
            appointment_type.id,
            now.date(),
            now.date() + timedelta(days=14),
            now,
            [],
        )
        assert slots
        for slot in slots:
            local_start, local_end = (
                slot.start.astimezone(clinic.zone),
                slot.end.astimezone(clinic.zone),
            )
            hours = clinic.hours_on(local_start.date())
            assert hours is not None
            assert hours.open <= local_start.time()
            assert local_end.time() <= hours.close
            assert (slot.end - slot.start) == timedelta(minutes=appointment_type.duration_minutes)
            opened = datetime.combine(local_start.date(), hours.open, tzinfo=clinic.zone)
            assert (local_start - opened) % timedelta(minutes=15) == timedelta(0)
            assert slot.start >= now + timedelta(minutes=60)


def test_open_slots_skip_closed_days_and_closed_dates(clinic: ClinicConfig, now: datetime) -> None:
    slots = open_slots(
        clinic, DEFAULTS, clinic.types[0].id, now.date(), now.date() + timedelta(days=45), now, []
    )
    days = {s.start.astimezone(clinic.zone).date() for s in slots}
    assert not days & clinic.closed_dates
    assert all(clinic.hours_on(d) is not None for d in days)


def test_last_slot_ends_exactly_at_closing_and_next_one_is_rejected(
    clinic: ClinicConfig, now: datetime, day: date
) -> None:
    hours = clinic.hours_on(day)
    assert hours is not None
    appointment_type = clinic.types[0]
    closing = datetime.combine(day, hours.close, tzinfo=clinic.zone)
    last_start = closing - timedelta(minutes=appointment_type.duration_minutes)
    assert gate(clinic, last_start, now).end == closing
    with pytest.raises(OutsideOfficeHoursError):
        gate(clinic, last_start + timedelta(minutes=15), now)


def test_slot_spanning_closing_time_is_rejected(
    clinic: ClinicConfig, now: datetime, day: date
) -> None:
    hours = clinic.hours_on(day)
    assert hours is not None
    start = datetime.combine(day, hours.close, tzinfo=clinic.zone) - timedelta(minutes=15)
    with pytest.raises(OutsideOfficeHoursError):
        gate(clinic, start, now, type_id=max(clinic.types, key=lambda t: t.duration_minutes).id)


def test_slot_before_opening_is_rejected_and_first_slot_allowed(
    clinic: ClinicConfig, now: datetime, day: date
) -> None:
    hours = clinic.hours_on(day)
    assert hours is not None
    opening = datetime.combine(day, hours.open, tzinfo=clinic.zone)
    assert gate(clinic, opening, now).start == opening
    with pytest.raises(OutsideOfficeHoursError):
        gate(clinic, opening - timedelta(minutes=15), now)


def test_weekly_closure_is_rejected(clinic: ClinicConfig, now: datetime) -> None:
    closed = next(
        now.date() + timedelta(days=n)
        for n in range(1, 8)
        if clinic.hours_on(now.date() + timedelta(days=n)) is None
        and (now.date() + timedelta(days=n)) not in clinic.closed_dates
    )
    with pytest.raises(OutsideOfficeHoursError):
        gate(clinic, local(clinic, closed, 10), now)


def test_seed_closed_date_is_rejected_even_on_an_open_weekday(
    clinic: ClinicConfig, now: datetime
) -> None:
    closed_date = min(clinic.closed_dates)
    with pytest.raises(ClosedDateError):
        gate(clinic, local(clinic, closed_date, 10), now)


def test_start_with_seconds_or_microseconds_is_off_grid(
    clinic: ClinicConfig, now: datetime, day: date
) -> None:
    hours = clinic.hours_on(day)
    assert hours is not None
    opening = datetime.combine(day, hours.open, tzinfo=clinic.zone)
    for stray in (timedelta(seconds=30), timedelta(microseconds=1)):
        with pytest.raises(OffGridError):
            gate(clinic, opening + timedelta(minutes=15) + stray, now)


def test_grid_follows_the_configured_interval(
    clinic: ClinicConfig, now: datetime, day: date
) -> None:
    hours = clinic.hours_on(day)
    assert hours is not None
    opening = datetime.combine(day, hours.open, tzinfo=clinic.zone)
    thirty = Settings(grid_minutes=30)
    assert (
        gate(clinic, opening + timedelta(minutes=30), now, settings=thirty).start.minute % 30 == 0
    )
    with pytest.raises(OffGridError):
        gate(clinic, opening + timedelta(minutes=15), now, settings=thirty)
    listed = open_slots(clinic, thirty, clinic.types[0].id, day, day, now, [])
    assert all((s.start - opening) % timedelta(minutes=30) == timedelta(0) for s in listed)


def test_off_grid_start_is_rejected(clinic: ClinicConfig, now: datetime, day: date) -> None:
    hours = clinic.hours_on(day)
    assert hours is not None
    start = datetime.combine(day, hours.open, tzinfo=clinic.zone) + timedelta(minutes=7)
    with pytest.raises(OffGridError):
        gate(clinic, start, now)


def test_past_notice_and_window_edges(clinic: ClinicConfig) -> None:
    now = local(clinic, date(2026, 12, 7), 9)
    with pytest.raises(SlotInPastError):
        gate(clinic, now - timedelta(minutes=15), now)
    with pytest.raises(InsufficientNoticeError):  # now == slot start is inside the notice period
        gate(clinic, now, now)
    with pytest.raises(InsufficientNoticeError):
        gate(clinic, now + timedelta(minutes=45), now)
    assert gate(clinic, now + timedelta(minutes=60), now).start == now + timedelta(minutes=60)
    edge = now + timedelta(days=DEFAULTS.booking_window_days)
    assert gate(clinic, edge, now).start == edge
    with pytest.raises(BeyondBookingWindowError):
        gate(clinic, edge + timedelta(minutes=15), now)


def test_unknown_type_is_rejected(clinic: ClinicConfig, now: datetime, day: date) -> None:
    with pytest.raises(UnknownAppointmentTypeError):
        gate(clinic, local(clinic, day, 10), now, type_id="massage")


def test_naive_datetimes_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Slot(start=datetime(2026, 12, 8, 9), end=datetime(2026, 12, 8, 10))  # noqa: DTZ001 - naive on purpose
    with pytest.raises(ValidationError):
        Slot.model_validate(
            {"start": "2026-12-08T10:00:00+00:00", "end": "2026-12-08T09:00:00+00:00"}
        )


def test_capacity_one_blocks_the_same_and_overlapping_slots_of_any_type(
    clinic: ClinicConfig, now: datetime, day: date, make_appointment: MakeAppointment
) -> None:
    longest = max(clinic.types, key=lambda t: t.duration_minutes).id
    shortest = min(clinic.types, key=lambda t: t.duration_minutes).id
    nine = local(clinic, day, 9)
    booked = [make_appointment(nine, type_id=longest)]
    with pytest.raises(SlotUnavailableError):
        gate(clinic, nine, now, booked, type_id=longest)
    with pytest.raises(SlotUnavailableError):  # different type starting inside the longer one
        gate(clinic, nine + timedelta(minutes=30), now, booked, type_id=shortest)
    end = booked[0].slot.end.astimezone(clinic.zone)
    assert gate(clinic, end, now, booked, type_id=shortest).start == end  # back-to-back is fine


def test_cancelled_appointments_free_their_slot(
    clinic: ClinicConfig, now: datetime, day: date, make_appointment: MakeAppointment
) -> None:
    nine = local(clinic, day, 9)
    cancelled = make_appointment(nine, status=Status.CANCELLED)
    assert gate(clinic, nine, now, [cancelled]).start == nine


def test_capacity_two_allows_two_but_not_three(
    clinic: ClinicConfig, now: datetime, day: date, make_appointment: MakeAppointment
) -> None:
    settings = Settings(slot_capacity=2)
    nine = local(clinic, day, 9)
    first = make_appointment(nine, name="Pat One")
    second = make_appointment(nine, name="Pat Two")
    assert gate(clinic, nine, now, [first], settings=settings).start == nine
    with pytest.raises(SlotUnavailableError):
        gate(clinic, nine, now, [first, second], settings=settings)


def test_capacity_counts_peak_concurrency_not_just_the_start_instant(
    clinic: ClinicConfig, make_appointment: MakeAppointment, day: date
) -> None:
    nine = local(clinic, day, 9)
    early = make_appointment(nine, name="A One")
    late = make_appointment(nine + timedelta(minutes=15), name="B Two")
    candidate = slot_for(clinic, max(clinic.types, key=lambda t: t.duration_minutes).id, nine)
    assert at_capacity([early, late], candidate, 2, None)
    assert not at_capacity([early, late], candidate, 3, None)


def test_patient_overlap_is_rejected_with_the_same_error_and_back_to_back_allowed(
    clinic: ClinicConfig, now: datetime, day: date, make_appointment: MakeAppointment
) -> None:
    settings = Settings(slot_capacity=2)  # overlap rule only bites once capacity allows it (A-06)
    nine = local(clinic, day, 9)
    mine = make_appointment(nine, name="Alex Doe")
    patient = PatientIdentity(name=" alex  DOE ", date_of_birth=mine.patient.date_of_birth)
    with pytest.raises(SlotUnavailableError) as overlap:
        gate(clinic, nine, now, [mine], settings=settings, patient=patient)
    with pytest.raises(SlotUnavailableError) as full:
        gate(clinic, nine, now, [mine, make_appointment(nine, name="Pat Two")], settings=settings)
    assert overlap.value.code == full.value.code
    assert str(overlap.value) == str(full.value)
    other = PatientIdentity(name="Someone Else", date_of_birth=mine.patient.date_of_birth)
    assert gate(clinic, nine, now, [mine], settings=settings, patient=other).start == nine
    end = mine.slot.end.astimezone(clinic.zone)
    assert gate(clinic, end, now, [mine], settings=settings, patient=patient).start == end


@pytest.mark.parametrize("capacity", [1, 2])
def test_reschedule_may_overlap_its_own_original(
    clinic: ClinicConfig, now: datetime, day: date, make_appointment: MakeAppointment, capacity: int
) -> None:
    settings = Settings(slot_capacity=capacity)
    nine = local(clinic, day, 9)
    mine = make_appointment(nine)
    shifted = nine + timedelta(minutes=15)
    patient = mine.patient
    with pytest.raises(SlotUnavailableError):
        gate(clinic, shifted, now, [mine], settings=settings, patient=patient)
    moved = gate(
        clinic, shifted, now, [mine], settings=settings, patient=patient, exclude_id=mine.id
    )
    assert moved.start == shifted


def test_open_slots_exclude_booked_times(
    clinic: ClinicConfig, now: datetime, day: date, make_appointment: MakeAppointment
) -> None:
    nine = local(clinic, day, 9)
    booked = make_appointment(nine)
    type_id = clinic.types[0].id
    slots = open_slots(clinic, DEFAULTS, type_id, day, day, now, [booked])
    assert all(not s.overlaps(booked.slot) for s in slots)
    assert any(s.start == booked.slot.end for s in slots)


def test_open_slots_are_clamped_to_the_booking_window_and_today(
    clinic: ClinicConfig, now: datetime
) -> None:
    slots = open_slots(
        clinic, DEFAULTS, clinic.types[0].id, date(2000, 1, 1), date(2100, 1, 1), now, []
    )
    assert slots
    assert min(s.start for s in slots) >= now
    assert max(s.start for s in slots) <= now + timedelta(days=DEFAULTS.booking_window_days)
    assert (
        open_slots(
            clinic, DEFAULTS, clinic.types[0].id, date(2000, 1, 1), date(2000, 1, 2), now, []
        )
        == []
    )


def test_slot_end_is_right_across_the_spring_forward_change(clinic: ClinicConfig) -> None:
    transition = date(2027, 3, 14)  # the seed zone springs forward at 02:00 local on this date
    before = local(clinic, transition, 1, 30)
    slot = slot_for(clinic, max(clinic.types, key=lambda t: t.duration_minutes).id, before)
    assert slot.end - slot.start == timedelta(minutes=60)  # slots are stored in UTC
    assert slot.end.astimezone(clinic.zone).hour == 3  # 01:30 + 60 real minutes is 03:30 local


def test_utc_offset_changes_across_dst_but_local_opening_does_not(clinic: ClinicConfig) -> None:
    type_id = clinic.types[0].id
    now = local(clinic, date(2027, 3, 8), 7)
    slots = open_slots(clinic, DEFAULTS, type_id, date(2027, 3, 12), date(2027, 3, 16), now, [])
    opening_by_day: dict[date, datetime] = {}
    for slot in slots:
        start = slot.start.astimezone(clinic.zone)
        opening_by_day.setdefault(start.date(), start)
    offsets = {d: s.utcoffset() for d, s in opening_by_day.items()}
    assert len(set(offsets.values())) == 2
    assert (
        len(
            {
                s.time()
                for s in opening_by_day.values()
                if clinic.hours_on(s.date()) == clinic.hours_on(date(2027, 3, 15))
            }
        )
        == 1
    )


def test_fall_back_keeps_slot_length_and_both_sides_of_the_change_work(
    clinic: ClinicConfig,
) -> None:
    transition = date(2027, 11, 7)  # the seed zone repeats 01:00-02:00 local on this date
    repeated = local(clinic, transition, 1, 30)
    slot = slot_for(clinic, max(clinic.types, key=lambda t: t.duration_minutes).id, repeated)
    assert slot.end - slot.start == timedelta(minutes=60)
    assert (
        slot.end.astimezone(clinic.zone).utcoffset()
        != slot.start.astimezone(clinic.zone).utcoffset()
    )
    now = local(clinic, date(2027, 11, 1), 7)
    type_id = clinic.types[0].id
    for day in (date(2027, 11, 6), date(2027, 11, 8)):  # day before and day after the change
        hours = clinic.hours_on(day)
        assert hours is not None
        closing = datetime.combine(day, hours.close, tzinfo=clinic.zone)
        slots = open_slots(clinic, DEFAULTS, type_id, day, day, now, [])
        assert slots[-1].end == closing  # the last slot still ends exactly at closing
        assert slots[0].start == datetime.combine(day, hours.open, tzinfo=clinic.zone)
        assert gate(clinic, slots[0].start, now, type_id=type_id) == slots[0]
    offsets = {
        open_slots(clinic, DEFAULTS, type_id, d, d, now, [])[0]
        .start.astimezone(clinic.zone)
        .utcoffset()
        for d in (date(2027, 11, 6), date(2027, 11, 8))
    }
    assert len(offsets) == 2
