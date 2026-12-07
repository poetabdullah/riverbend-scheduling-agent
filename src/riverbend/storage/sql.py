"""SQLAlchemy implementation of the Store interface (A-17)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from riverbend.domain.types import Appointment, PatientIdentity, Slot, Status
from riverbend.storage.models import (
    AppointmentEventRow,
    AppointmentRow,
    HandoffRow,
    IdempotencyRow,
    PatientRow,
)
from riverbend.storage.repository import HistoryEntry, StoredResponse, UnitOfWork


def _to_domain(row: AppointmentRow, patient: PatientRow) -> Appointment:
    return Appointment(
        id=UUID(row.id),
        code=row.code,
        type_id=row.type_id,
        slot=Slot(start=row.start_utc, end=row.end_utc),
        patient=PatientIdentity(name=patient.display_name, date_of_birth=patient.date_of_birth),
        status=Status(row.status),
    )


class SqlUnitOfWork:
    def __init__(self, session: Session) -> None:
        self._s = session

    def _load(self, *conditions: object) -> list[Appointment]:
        query = (
            select(AppointmentRow, PatientRow)
            .join(PatientRow, PatientRow.id == AppointmentRow.patient_id)
            .where(*conditions)  # type: ignore[arg-type]  # SQLAlchemy accepts column expressions
            .order_by(AppointmentRow.start_utc)
        )
        return [_to_domain(a, p) for a, p in self._s.execute(query).all()]

    def get_appointment(self, appointment_id: UUID) -> Appointment | None:
        found = self._load(AppointmentRow.id == str(appointment_id))
        return found[0] if found else None

    def find_by_code(self, code: str) -> list[Appointment]:
        return self._load(AppointmentRow.code == code)

    def find_by_patient_key(self, key: tuple[str, date]) -> list[Appointment]:
        return self._load(PatientRow.name_key == key[0], PatientRow.date_of_birth == key[1])

    def active_between(self, start: datetime, end: datetime) -> list[Appointment]:
        return self._load(
            AppointmentRow.status != Status.CANCELLED.value,
            AppointmentRow.start_utc < end,
            AppointmentRow.end_utc > start,
        )

    def all_appointments(self) -> list[Appointment]:
        """Every appointment whatever its status, for audit views and the demo."""
        return self._load()

    def all_active(self) -> list[Appointment]:
        return self._load(AppointmentRow.status != Status.CANCELLED.value)

    def _patient_id(self, identity: PatientIdentity) -> str:
        name_key, birth = identity.key
        existing = self._s.scalar(
            select(PatientRow).where(
                PatientRow.name_key == name_key, PatientRow.date_of_birth == birth
            )
        )
        if existing is not None:
            return existing.id
        patient = PatientRow(
            id=str(uuid4()),
            name_key=name_key,
            display_name=" ".join(identity.name.split()),
            date_of_birth=birth,
        )
        self._s.add(patient)
        self._s.flush()
        return patient.id

    def _event(
        self,
        appointment: Appointment,
        event: str,
        from_status: Status | None,
        session_id: str,
        now: datetime,
    ) -> None:
        self._s.add(
            AppointmentEventRow(
                appointment_id=str(appointment.id),
                at=now,
                event=event,
                from_status=None if from_status is None else from_status.value,
                to_status=appointment.status.value,
                start_utc=appointment.slot.start,
                end_utc=appointment.slot.end,
                session_id=session_id,
            )
        )

    def add_appointment(self, appointment: Appointment, session_id: str, now: datetime) -> None:
        self._s.add(
            AppointmentRow(
                id=str(appointment.id),
                code=appointment.code,
                type_id=appointment.type_id,
                start_utc=appointment.slot.start,
                end_utc=appointment.slot.end,
                status=appointment.status.value,
                patient_id=self._patient_id(appointment.patient),
                created_at=now,
            )
        )
        self._s.flush()
        self._event(appointment, "booked", None, session_id, now)

    def save_appointment(
        self, appointment: Appointment, event: str, session_id: str, now: datetime
    ) -> None:
        row = self._s.get_one(AppointmentRow, str(appointment.id))
        previous = Status(row.status)
        row.status = appointment.status.value
        row.start_utc = appointment.slot.start
        row.end_utc = appointment.slot.end
        self._event(appointment, event, previous, session_id, now)

    def count_session_bookings(self, session_id: str) -> int:
        count = self._s.scalar(
            select(func.count())
            .select_from(AppointmentEventRow)
            .where(
                AppointmentEventRow.session_id == session_id, AppointmentEventRow.event == "booked"
            )
        )
        return int(count or 0)

    def history(self, appointment_id: UUID) -> list[HistoryEntry]:
        rows = self._s.scalars(
            select(AppointmentEventRow)
            .where(AppointmentEventRow.appointment_id == str(appointment_id))
            .order_by(AppointmentEventRow.id)
        )
        return [
            HistoryEntry(
                at=r.at,
                event=r.event,
                from_status=None if r.from_status is None else Status(r.from_status),
                to_status=Status(r.to_status),
                session_id=r.session_id,
            )
            for r in rows
        ]

    def flag_of(self, appointment_id: UUID) -> str | None:
        return self._s.get_one(AppointmentRow, str(appointment_id)).flag

    def set_flag(self, appointment_id: UUID, reason: str | None) -> None:
        self._s.get_one(AppointmentRow, str(appointment_id)).flag = reason

    def get_idempotent(self, session_id: str, key: str) -> StoredResponse | None:
        row = self._s.get(IdempotencyRow, (session_id, key))
        if row is None:
            return None
        return StoredResponse(row.payload_hash, row.status_code, row.body)

    def put_idempotent(
        self, session_id: str, key: str, response: StoredResponse, now: datetime
    ) -> None:
        self._s.add(
            IdempotencyRow(
                session_id=session_id,
                key=key,
                payload_hash=response.payload_hash,
                status_code=response.status_code,
                body=response.body,
                created_at=now,
            )
        )

    def add_handoff(self, reference: str, session_id: str, reason: str, now: datetime) -> None:
        self._s.add(
            HandoffRow(reference=reference, created_at=now, session_id=session_id, reason=reason)
        )


class SqlStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @contextmanager
    def begin(self, *, write: bool) -> Iterator[UnitOfWork]:
        """One transaction. Write units take the database write lock immediately."""
        mode = "IMMEDIATE" if write else "DEFERRED"
        with self._engine.connect().execution_options(sqlite_begin=mode) as connection:
            session = Session(bind=connection, expire_on_commit=False)
            try:
                yield SqlUnitOfWork(session)
                session.commit()
            except BaseException:
                session.rollback()
                raise
            finally:
                session.close()
