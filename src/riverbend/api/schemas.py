"""Request and response models. Times are ISO-8601 with offset in the hospital zone (R-103)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

SessionId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{8,100}$")]
IdempotencyKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{8,100}$")]
PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Weekday = Literal["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AppointmentTypeOut(BaseModel):
    id: str
    name: str
    duration_minutes: int


class SlotOut(BaseModel):
    start: datetime
    end: datetime
    description: str


class AvailabilityOut(BaseModel):
    type: str
    slots: list[SlotOut]
    has_more: bool


class AppointmentOut(BaseModel):
    """What an appointment looks like to callers. No date of birth, and only a code hint."""

    id: str
    type: str
    type_name: str
    start: datetime
    end: datetime
    description: str
    status: str
    code_hint: str
    patient_name: str
    flag: str | None


class ActionOut(BaseModel):
    dry_run: bool
    summary: str
    appointment: AppointmentOut
    code: str | None = Field(default=None, description="The full code, only when a booking is made")


class LookupIn(Strict):
    code: str | None = Field(default=None, max_length=32)
    name: PersonName | None = None
    date_of_birth: date | None = None

    @model_validator(mode="after")
    def _one_method(self) -> Self:
        by_code = self.code is not None
        by_identity = self.name is not None and self.date_of_birth is not None
        partial = (self.name is None) != (self.date_of_birth is None)
        if by_code == by_identity or partial or (by_code and by_identity):
            raise ValueError("give either a code, or both name and date_of_birth")
        return self


class LookupOut(BaseModel):
    appointments: list[AppointmentOut]
    grant_expires_at: datetime


class BookIn(Strict):
    type: str = Field(max_length=64)
    start: AwareDatetime
    name: PersonName
    date_of_birth: date


class RescheduleIn(Strict):
    start: AwareDatetime
    type: str | None = Field(default=None, max_length=64)


class InsuranceOut(BaseModel):
    result: Literal["accepted", "clarify", "not_listed"]
    candidates: list[str]
    notes: str


class ClinicInfoOut(BaseModel):
    name: str
    time_zone: str
    phone: str
    address: str
    directions: str
    parking: str
    public_transit: str
    hours: list[str]
    hours_notes: str
    closed_dates: list[date]
    faq: list[dict[str, str]]


class HandoffIn(Strict):
    reason: str = Field(default="", max_length=200)


class HandoffOut(BaseModel):
    reference: str
    phone: str
    hours: list[str]
    message: str
