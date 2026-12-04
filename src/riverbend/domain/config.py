"""Clinic facts loaded from the seed (R-56) and tunable rule settings (R-14, R-15)."""

from __future__ import annotations

import json
from datetime import date, time
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field

from riverbend.domain.errors import UnknownAppointmentTypeError
from riverbend.domain.types import AppointmentType, Frozen


class DayHours(Frozen):
    open: time
    close: time


class FaqEntry(Frozen):
    question: str
    answer: str


class ClinicConfig(Frozen):
    """Typed view of data/seed.json. Nothing here is hard-coded; it all comes from the file."""

    time_zone: str
    weekly_hours: dict[str, DayHours | None]
    closed_dates: frozenset[date]
    types: tuple[AppointmentType, ...]
    accepted_plans: tuple[str, ...]
    insurance_notes: str
    faq: tuple[FaqEntry, ...]
    hospital_name: str
    phone: str
    address: str
    directions: str
    parking: str
    public_transit: str
    hours_notes: str

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.time_zone)

    def hours_on(self, day: date) -> DayHours | None:
        """Office hours for a calendar date, or None when closed (weekly closure or closed date)."""
        if day in self.closed_dates:
            return None
        return self.weekly_hours[day.strftime("%A").lower()]

    def type_by_id(self, type_id: str) -> AppointmentType:
        for appointment_type in self.types:
            if appointment_type.id == type_id:
                return appointment_type
        raise UnknownAppointmentTypeError(f"unknown appointment type: {type_id}")


class Settings(BaseModel):
    """Rule knobs with documented defaults (A-06); the API builds this from the environment."""

    model_config = ConfigDict(frozen=True)

    slot_capacity: int = Field(default=1, ge=1)
    grid_minutes: int = Field(default=15, ge=1)
    min_notice_minutes: int = Field(default=60, ge=0)
    booking_window_days: int = Field(default=60, ge=1)
    grant_ttl_minutes: int = Field(default=15, ge=1)
    session_attempt_limit: int = Field(default=3, ge=1)
    global_failures_per_minute: int = Field(default=10, ge=1)
    max_upcoming_per_patient: int = Field(default=3, ge=1)
    max_bookings_per_session: int = Field(default=2, ge=1)


def _hours(raw: dict[str, str] | None) -> DayHours | None:
    if raw is None:
        return None
    return DayHours(open=time.fromisoformat(raw["open"]), close=time.fromisoformat(raw["close"]))


def _address_line(address: dict[str, str]) -> str:
    street = ", ".join(part for part in (address["street"], address.get("suite")) if part)
    return f"{street}, {address['city']}, {address['state']} {address['postalCode']}"


def load_seed(path: Path) -> ClinicConfig:
    seed = json.loads(path.read_text(encoding="utf-8"))
    hospital = seed["hospital"]
    hours = seed["officeHours"]
    weekdays = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    return ClinicConfig(
        time_zone=hospital["timeZone"],
        weekly_hours={day: _hours(hours[day]) for day in weekdays},
        closed_dates=frozenset(date.fromisoformat(d) for d in hours["closedDates"]),
        types=tuple(
            AppointmentType(id=t["id"], name=t["name"], duration_minutes=t["durationMinutes"])
            for t in seed["appointmentTypes"]
        ),
        accepted_plans=tuple(seed["insurance"]["acceptedPlans"]),
        insurance_notes=seed["insurance"]["notes"],
        faq=tuple(FaqEntry(question=f["question"], answer=f["answer"]) for f in seed["faq"]),
        hospital_name=hospital["name"],
        phone=hospital["phone"],
        address=_address_line(hospital["address"]),
        directions=hospital["directions"],
        parking=hospital["parking"],
        public_transit=hospital["publicTransit"],
        hours_notes=hours["notes"],
    )
