"""Slot narrowing, anti-hoarding limits, seed-change fit check and read-back text (A-15, A-16)."""

from collections.abc import Callable
from datetime import date, datetime, time, timedelta

import pytest

from riverbend.domain.config import ClinicConfig, Settings
from riverbend.domain.display import describe_hours, describe_slot
from riverbend.domain.errors import (
    ClosedDateError,
    OffGridError,
    OutsideOfficeHoursError,
    SessionBookingLimitError,
    TooManyUpcomingError,
)
from riverbend.domain.limits import check_session_bookings, check_upcoming_limit
from riverbend.domain.scheduling import (
    PartOfDay,
    SlotFilter,
    clinic_fit_error,
    narrow_slots,
    open_slots,
    slot_for,
)
from riverbend.domain.types import Appointment, Status

MakeAppointment = Callable[..., Appointment]
NOW = datetime.fromisoformat("2026-12-07T14:00:00+00:00")  # 07:00 local (MST)


def two_weeks(clinic: ClinicConfig) -> list:  # type: ignore[type-arg]  # list of Slot, kept short
    type_id = clinic.types[-1].id
    return open_slots(
        clinic, Settings(), type_id, NOW.date(), NOW.date() + timedelta(days=14), NOW, []
    )


def test_limit_keeps_the_earliest_slots(clinic: ClinicConfig) -> None:
    slots = two_weeks(clinic)
    narrowed = narrow_slots(clinic, slots, SlotFilter(limit=5))
    assert narrowed == slots[:5]


@pytest.mark.parametrize(
    ("part", "low", "high"),
    [
        (PartOfDay.MORNING, time(0), time(12)),
        (PartOfDay.AFTERNOON, time(12), time(17)),
        (PartOfDay.EVENING, time(17), time(23, 59)),
    ],
)
def test_part_of_day_filters_by_local_start_time(
    clinic: ClinicConfig, part: PartOfDay, low: time, high: time
) -> None:
    narrowed = narrow_slots(clinic, two_weeks(clinic), SlotFilter(part_of_day=part, limit=500))
    assert narrowed
    assert all(low <= s.start.astimezone(clinic.zone).time() < high for s in narrowed)


def test_weekday_after_and_before_combine(clinic: ClinicConfig) -> None:
    wanted = SlotFilter(
        weekdays=frozenset({"tuesday"}), after=time(15, 0), before=time(16, 0), limit=50
    )
    narrowed = narrow_slots(clinic, two_weeks(clinic), wanted)
    assert narrowed
    for slot in narrowed:
        local = slot.start.astimezone(clinic.zone)
        assert local.strftime("%A") == "Tuesday"
        assert time(15, 0) <= local.time() < time(16, 0)


def test_after_widens_nothing_beyond_the_part_of_day(clinic: ClinicConfig) -> None:
    wanted = SlotFilter(part_of_day=PartOfDay.AFTERNOON, after=time(8, 0), limit=500)
    narrowed = narrow_slots(clinic, two_weeks(clinic), wanted)
    assert all(s.start.astimezone(clinic.zone).time() >= time(12, 0) for s in narrowed)


def test_no_match_returns_an_empty_list(clinic: ClinicConfig) -> None:
    assert narrow_slots(clinic, two_weeks(clinic), SlotFilter(weekdays=frozenset({"sunday"}))) == []


def test_clinic_fit_error_reports_hours_closed_dates_and_grid(clinic: ClinicConfig) -> None:
    type_id = clinic.types[0].id
    monday = date(2026, 12, 7)
    hours = clinic.hours_on(monday)
    assert hours is not None
    opening = datetime.combine(monday, hours.open, tzinfo=clinic.zone)
    assert clinic_fit_error(clinic, Settings(), slot_for(clinic, type_id, opening)) is None
    early = slot_for(clinic, type_id, opening - timedelta(hours=1))
    assert isinstance(clinic_fit_error(clinic, Settings(), early), OutsideOfficeHoursError)
    off_grid = slot_for(clinic, type_id, opening + timedelta(minutes=5))
    assert isinstance(clinic_fit_error(clinic, Settings(), off_grid), OffGridError)
    closed = datetime.combine(min(clinic.closed_dates), time(10), tzinfo=clinic.zone)
    assert isinstance(
        clinic_fit_error(clinic, Settings(), slot_for(clinic, type_id, closed)), ClosedDateError
    )


def test_upcoming_limit_counts_only_active_future_appointments(
    make_appointment: MakeAppointment,
) -> None:
    settings = Settings(max_upcoming_per_patient=2)
    future = [make_appointment(NOW + timedelta(days=d)) for d in (1, 2)]
    check_upcoming_limit(future[:1], NOW, settings)
    check_upcoming_limit([*future[:1], make_appointment(NOW - timedelta(days=1))], NOW, settings)
    cancelled = make_appointment(NOW + timedelta(days=3), status=Status.CANCELLED)
    check_upcoming_limit([*future[:1], cancelled], NOW, settings)
    with pytest.raises(TooManyUpcomingError) as error:
        check_upcoming_limit(future, NOW, settings)
    assert error.value.code == "too_many_upcoming_appointments"


def test_session_booking_limit_is_inclusive_of_the_maximum() -> None:
    settings = Settings(max_bookings_per_session=2)
    check_session_bookings(1, settings)
    with pytest.raises(SessionBookingLimitError) as error:
        check_session_bookings(2, settings)
    assert error.value.code == "session_booking_limit"


def test_describe_slot_has_weekday_day_month_time_and_zone_abbreviation(
    clinic: ClinicConfig,
) -> None:
    morning = slot_for(clinic, clinic.types[0].id, datetime(2026, 12, 8, 9, 5, tzinfo=clinic.zone))
    assert describe_slot(clinic, morning) == "Tuesday 8 December at 9:05 AM MST"
    summer = slot_for(clinic, clinic.types[0].id, datetime(2027, 7, 6, 12, 0, tzinfo=clinic.zone))
    assert describe_slot(clinic, summer) == "Tuesday 6 July at 12:00 PM MDT"
    evening = slot_for(
        clinic, clinic.types[0].id, datetime(2026, 12, 10, 18, 30, tzinfo=clinic.zone)
    )
    assert describe_slot(clinic, evening) == "Thursday 10 December at 6:30 PM MST"


def test_describe_hours_lists_every_weekday_from_the_seed(clinic: ClinicConfig) -> None:
    lines = describe_hours(clinic)
    assert len(lines) == 7
    assert lines[0].startswith("Monday: ")
    assert any(line.endswith("closed") for line in lines)
