"""Slot narrowing, anti-hoarding limits, seed-change fit check and read-back text (A-15, A-16)."""

from collections.abc import Callable, Sequence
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
    matching_slots,
    open_slots,
    pick_slots,
    slot_for,
)
from riverbend.domain.types import Appointment, Slot, Status

MakeAppointment = Callable[..., Appointment]


def narrow_slots(clinic: ClinicConfig, slots: Sequence[Slot], wanted: SlotFilter) -> list[Slot]:
    """Filter, then pick: the two steps the availability route takes."""
    return pick_slots(clinic, matching_slots(clinic, slots, wanted), wanted)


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
        (PartOfDay.AFTERNOON, time(13), time(17)),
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


# ----- spreading the offered slots (A-15) ------------------------------------------


def afternoon_slots(clinic: ClinicConfig, days: int = 14) -> list:  # type: ignore[type-arg]
    slots = open_slots(
        clinic,
        Settings(),
        clinic.types[-1].id,
        NOW.date(),
        NOW.date() + timedelta(days=days),
        NOW,
        [],
    )
    return matching_slots(clinic, slots, SlotFilter(part_of_day=PartOfDay.AFTERNOON))


def local_day_and_time(clinic: ClinicConfig, slot: Slot) -> tuple[date, time]:
    local = slot.start.astimezone(clinic.zone)
    return local.date(), local.time()


def test_the_afternoon_starts_at_one_and_the_lunch_hour_is_in_neither_half(
    clinic: ClinicConfig,
) -> None:
    slots = open_slots(clinic, Settings(), clinic.types[-1].id, NOW.date(), NOW.date(), NOW, [])
    for part in (PartOfDay.MORNING, PartOfDay.AFTERNOON):
        chosen = matching_slots(clinic, slots, SlotFilter(part_of_day=part))
        times = {local_day_and_time(clinic, s)[1] for s in chosen}
        assert time(12, 0) not in times
        assert time(12, 45) not in times
    afternoon = matching_slots(clinic, slots, SlotFilter(part_of_day=PartOfDay.AFTERNOON))
    assert min(local_day_and_time(clinic, s)[1] for s in afternoon) == time(13, 0)


def test_a_spread_offers_different_days_and_times_not_five_in_a_row(clinic: ClinicConfig) -> None:
    matches = afternoon_slots(clinic)
    chosen = pick_slots(clinic, matches, SlotFilter(limit=5, spread=True))
    days = [local_day_and_time(clinic, s)[0] for s in chosen]
    times = {local_day_and_time(clinic, s)[1] for s in chosen}
    assert len(chosen) == 5
    assert len(set(days)) == 5
    assert len(times) >= 2
    assert chosen == sorted(chosen, key=lambda s: s.start)
    assert chosen != matches[:5]


def test_a_single_day_is_spread_across_the_day_including_both_ends(clinic: ClinicConfig) -> None:
    matches = afternoon_slots(clinic, days=0)
    chosen = pick_slots(clinic, matches, SlotFilter(limit=5, spread=True))
    assert len(chosen) == 5
    assert chosen[0] == matches[0]
    assert chosen[-1] == matches[-1]
    assert len({local_day_and_time(clinic, s)[1] for s in chosen}) == 5


def test_with_fewer_days_than_slots_the_picks_are_shared_out(clinic: ClinicConfig) -> None:
    two_days = afternoon_slots(clinic, days=1)
    days = {local_day_and_time(clinic, s)[0] for s in two_days}
    chosen = pick_slots(clinic, two_days, SlotFilter(limit=5, spread=True))
    assert len(days) == 2
    assert len(chosen) == 5
    assert {local_day_and_time(clinic, s)[0] for s in chosen} == days
    four_days = [
        s
        for s in afternoon_slots(clinic, days=6)
        if local_day_and_time(clinic, s)[0] < NOW.date() + timedelta(days=4)
    ]
    again = pick_slots(clinic, four_days, SlotFilter(limit=5, spread=True))
    assert len(again) == 5
    assert len({local_day_and_time(clinic, s)[0] for s in again}) == 4


def test_a_day_with_too_few_slots_is_topped_up_with_the_earliest_unused(
    clinic: ClinicConfig,
) -> None:
    long_day = afternoon_slots(clinic, days=0)
    next_day = [s for s in afternoon_slots(clinic, days=1) if s not in long_day][:1]
    chosen = pick_slots(clinic, [*long_day, *next_day], SlotFilter(limit=5, spread=True))
    assert len(chosen) == 5
    assert next_day[0] in chosen


def test_a_single_slot_request_and_an_empty_search_are_handled(clinic: ClinicConfig) -> None:
    matches = afternoon_slots(clinic)
    assert len(pick_slots(clinic, matches, SlotFilter(limit=1, spread=True))) == 1
    assert pick_slots(clinic, [], SlotFilter(spread=True)) == []
    assert pick_slots(clinic, matches, SlotFilter(limit=3)) == matches[:3]


def test_fewer_matches_than_the_limit_are_all_returned(clinic: ClinicConfig) -> None:
    few = afternoon_slots(clinic)[:3]
    assert pick_slots(clinic, few, SlotFilter(limit=5, spread=True)) == few
