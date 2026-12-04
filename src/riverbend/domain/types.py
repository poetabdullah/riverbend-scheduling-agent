"""Domain types (R-07, R-40, R-91): frozen models; datetimes are always timezone-aware (R-103)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from enum import StrEnum
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Status(StrEnum):
    BOOKED = "booked"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class AppointmentType(Frozen):
    id: str
    name: str
    duration_minutes: int = Field(gt=0)


class Slot(Frozen):
    start: AwareDatetime
    end: AwareDatetime

    @field_validator("start", "end")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        """Store instants in UTC: comparing and subtracting two datetimes that share a ZoneInfo
        uses wall-clock time and ignores DST, so local values are for display only (R-103)."""
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def _ordered(self) -> Slot:
        if self.end <= self.start:
            raise ValueError("slot end must be after its start")
        return self

    def overlaps(self, other: Slot) -> bool:
        return self.start < other.end and other.start < self.end


class PatientIdentity(Frozen):
    name: str = Field(min_length=1)
    date_of_birth: date

    @property
    def key(self) -> tuple[str, date]:
        """Identity used for matching: whitespace-collapsed, case-folded name plus exact DOB."""
        return " ".join(self.name.split()).casefold(), self.date_of_birth


class Appointment(Frozen):
    id: UUID
    code: str
    type_id: str
    slot: Slot
    patient: PatientIdentity
    status: Status = Status.BOOKED

    @property
    def active(self) -> bool:
        return self.status is not Status.CANCELLED
