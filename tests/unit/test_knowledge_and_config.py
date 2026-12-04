"""Insurance matching (R-44, R-46) and the seed-backed config (R-07, R-56)."""

import json
from datetime import date, time, timedelta
from pathlib import Path

import pytest

from riverbend.domain.config import ClinicConfig
from riverbend.domain.errors import UnknownAppointmentTypeError
from riverbend.domain.knowledge import MatchKind, match_plan


def test_every_listed_plan_matches_exactly_whatever_the_case(clinic: ClinicConfig) -> None:
    for plan in clinic.accepted_plans:
        for variant in (plan, plan.upper(), plan.lower(), f"  {plan}  "):
            result = match_plan(variant, clinic.accepted_plans)
            assert (result.kind, result.candidates) == (MatchKind.ACCEPTED, (plan,))


def test_a_near_match_asks_instead_of_answering(clinic: ClinicConfig) -> None:
    result = match_plan("Blue Cross", clinic.accepted_plans)
    assert result.kind is MatchKind.CLARIFY
    assert any("Blue Cross" in plan for plan in result.candidates)
    assert match_plan("Aetnaa", clinic.accepted_plans).kind is MatchKind.CLARIFY
    assert match_plan("Medicaid", clinic.accepted_plans).kind is MatchKind.CLARIFY
    typo = match_plan("blu cross", clinic.accepted_plans)
    assert typo.kind is MatchKind.CLARIFY
    assert any("Blue Cross" in plan for plan in typo.candidates)
    assert match_plan("Totally Unknown Health", clinic.accepted_plans).kind is MatchKind.NOT_LISTED


@pytest.mark.parametrize("query", ["Totally Unknown Health", "", "   "])
def test_an_unlisted_plan_is_not_listed(clinic: ClinicConfig, query: str) -> None:
    assert match_plan(query, clinic.accepted_plans).kind is MatchKind.NOT_LISTED


def test_seed_loads_into_typed_config(clinic: ClinicConfig) -> None:
    assert len(clinic.types) == 4
    assert clinic.zone.key == clinic.time_zone
    assert clinic.type_by_id(clinic.types[0].id) is clinic.types[0]
    assert clinic.faq
    assert clinic.accepted_plans
    assert clinic.insurance_notes
    assert clinic.phone
    assert clinic.address
    assert clinic.directions
    assert clinic.parking
    assert clinic.hours_notes


def test_hours_are_none_on_closed_dates_and_closed_weekdays(clinic: ClinicConfig) -> None:
    assert clinic.hours_on(min(clinic.closed_dates)) is None
    closed_weekdays = [d for d, hours in clinic.weekly_hours.items() if hours is None]
    assert closed_weekdays


def test_unknown_type_raises_a_stable_code(clinic: ClinicConfig) -> None:
    with pytest.raises(UnknownAppointmentTypeError) as error:
        clinic.type_by_id("nope")
    assert error.value.code == "unknown_appointment_type"


def test_hours_match_the_raw_seed_for_every_weekday_and_dates_override_them(
    clinic: ClinicConfig,
) -> None:
    raw = json.loads((Path(__file__).resolve().parents[2] / "data" / "seed.json").read_text())
    monday = date(2026, 12, 7)
    for offset in range(7):
        day = monday + timedelta(days=offset)
        expected = raw["officeHours"][day.strftime("%A").lower()]
        actual = clinic.hours_on(day)
        if expected is None:
            assert actual is None
        else:
            assert actual is not None
            assert actual.open == time.fromisoformat(expected["open"])
            assert actual.close == time.fromisoformat(expected["close"])
    open_weekday_closed_date = [
        d for d in clinic.closed_dates if clinic.weekly_hours[d.strftime("%A").lower()]
    ]
    assert open_weekday_closed_date
    assert all(clinic.hours_on(d) is None for d in open_weekday_closed_date)
