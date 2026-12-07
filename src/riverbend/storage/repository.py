"""The storage seam: the domain and API see these interfaces, never SQLAlchemy (A-17)."""

from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol
from uuid import UUID

from riverbend.domain.types import Appointment, Status


@dataclass(frozen=True)
class StoredResponse:
    payload_hash: str
    status_code: int
    body: str


@dataclass(frozen=True)
class HistoryEntry:
    at: datetime
    event: str
    from_status: Status | None
    to_status: Status
    session_id: str


class UnitOfWork(Protocol):
    """One transaction. Write units take SQLite's write lock up front (BEGIN IMMEDIATE), so a
    capacity check and the insert that follows it cannot interleave with another writer."""

    def get_appointment(self, appointment_id: UUID) -> Appointment | None: ...
    def find_by_code(self, code: str) -> list[Appointment]: ...
    def find_by_patient_key(self, key: tuple[str, date]) -> list[Appointment]: ...
    def active_between(self, start: datetime, end: datetime) -> list[Appointment]: ...
    def all_active(self) -> list[Appointment]: ...
    def all_appointments(self) -> list[Appointment]: ...
    def add_appointment(self, appointment: Appointment, session_id: str, now: datetime) -> None: ...
    def save_appointment(
        self, appointment: Appointment, event: str, session_id: str, now: datetime
    ) -> None: ...
    def count_session_bookings(self, session_id: str) -> int: ...
    def history(self, appointment_id: UUID) -> list[HistoryEntry]: ...
    def flag_of(self, appointment_id: UUID) -> str | None: ...
    def set_flag(self, appointment_id: UUID, reason: str | None) -> None: ...
    def get_idempotent(self, session_id: str, key: str) -> StoredResponse | None: ...
    def put_idempotent(
        self, session_id: str, key: str, response: StoredResponse, now: datetime
    ) -> None: ...
    def add_handoff(self, reference: str, session_id: str, reason: str, now: datetime) -> None: ...


class Store(Protocol):
    def begin(self, *, write: bool) -> AbstractContextManager[UnitOfWork]: ...
