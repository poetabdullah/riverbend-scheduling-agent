"""Application service: every route calls one method here; all rules come from the domain layer.

Writes happen inside one write transaction, so the capacity check and the insert are atomic (R-14,
R-97). Prepare is a dry run of the same code path, which keeps read-back and commit consistent.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from uuid import UUID, uuid4

from riverbend.clock import Clock
from riverbend.domain import lifecycle
from riverbend.domain.config import ClinicConfig, Settings
from riverbend.domain.display import describe_hours, describe_slot
from riverbend.domain.errors import (
    DomainError,
    UnknownAppointmentTypeError,
)
from riverbend.domain.knowledge import match_plan
from riverbend.domain.limits import check_session_bookings, check_upcoming_limit
from riverbend.domain.scheduling import (
    SlotFilter,
    check_slot,
    clinic_fit_error,
    matching_slots,
    open_slots,
    pick_slots,
    slot_for,
)
from riverbend.domain.types import Appointment, PatientIdentity, Slot
from riverbend.domain.verification import (
    AttemptTracker,
    GrantStore,
    match_code,
    match_identity,
    new_confirmation_code,
    new_handoff_reference,
    normalise_code,
    require_match,
    session_fingerprint,
)
from riverbend.storage.repository import Store, StoredResponse, UnitOfWork

from .errors import ApiError, from_domain, invalid_request, key_reused, not_found, same_time
from .schemas import (
    ActionOut,
    AppointmentOut,
    AppointmentTypeOut,
    AvailabilityOut,
    BookIn,
    ClinicInfoOut,
    HandoffOut,
    InsuranceOut,
    LookupIn,
    LookupOut,
    RescheduleIn,
    SlotOut,
)

MAX_RANGE_DAYS = 120
MAX_SLOTS = 20
EARLIEST_BIRTH = date(1900, 1, 1)


@dataclass
class LookupAttempt:
    """One reserved verification attempt. Releasing it is safe to do twice: the route releases it
    if the request is cancelled at any point, and the lookup releases it when it finishes, so
    whichever comes second must not count the attempt again (that would go past the limit)."""

    session_id: str
    _tracker: AttemptTracker
    delay_seconds: float = 0.0
    _released: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def release(self, *, failed: bool) -> None:
        with self._lock:
            if self._released:
                return
            self._released = True
        self._tracker.end_attempt(self.session_id, failed=failed)


@dataclass
class Service:
    config: ClinicConfig
    settings: Settings
    store: Store
    clock: Clock
    grants: GrantStore
    attempts: AttemptTracker
    sleep: Callable[[float], Awaitable[None]]
    # Where codes and references come from. Production keeps the CSPRNG; the offline replays hand
    # out the values a recording quoted, so a tool result and the reply that repeats it agree.
    code_source: Callable[[], str] = new_confirmation_code
    reference_source: Callable[[], str] = new_handoff_reference

    # ----- reference data -------------------------------------------------

    def types(self) -> list[AppointmentTypeOut]:
        return [
            AppointmentTypeOut(id=t.id, name=t.name, duration_minutes=t.duration_minutes)
            for t in self.config.types
        ]

    def clinic_info(self) -> ClinicInfoOut:
        c = self.config
        return ClinicInfoOut(
            name=c.hospital_name,
            time_zone=c.time_zone,
            phone=c.phone,
            address=c.address,
            directions=c.directions,
            parking=c.parking,
            public_transit=c.public_transit,
            hours=describe_hours(c),
            hours_notes=c.hours_notes,
            closed_dates=sorted(c.closed_dates),
            faq=[{"question": f.question, "answer": f.answer} for f in c.faq],
        )

    def insurance(self, plan: str) -> InsuranceOut:
        result = match_plan(plan, self.config.accepted_plans)
        return InsuranceOut(
            result=result.kind.value,
            candidates=list(result.candidates),
            notes=self.config.insurance_notes,
        )

    # ----- availability ---------------------------------------------------

    def availability(
        self, type_id: str, from_date: date, to_date: date, wanted: SlotFilter
    ) -> AvailabilityOut:
        if to_date < from_date or (to_date - from_date).days > MAX_RANGE_DAYS:
            raise invalid_request(f"`to` must be on or after `from`, within {MAX_RANGE_DAYS} days")
        try:
            self.config.type_by_id(type_id)
            zone = self.config.zone
            start = datetime.combine(from_date, time.min, tzinfo=zone)
            try:
                end = datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=zone)
            except OverflowError:
                raise invalid_request("`to` is too far in the future") from None
            with self.store.begin(write=False) as uow:
                booked = uow.active_between(start, end)
            slots = open_slots(
                self.config, self.settings, type_id, from_date, to_date, self.clock.now(), booked
            )
        except DomainError as error:
            raise from_domain(error) from error
        matches = matching_slots(self.config, slots, wanted)
        chosen = pick_slots(
            self.config, matches, replace(wanted, limit=min(wanted.limit, MAX_SLOTS))
        )
        return AvailabilityOut(
            type=type_id,
            slots=[self._slot_out(s) for s in chosen],
            has_more=len(matches) > len(chosen),
        )

    # ----- verification ---------------------------------------------------

    # A lookup is three steps so that the delay under attack never holds a worker thread: reserve
    # the attempt and learn the delay (quick, in memory), wait for it without blocking a thread
    # (the route awaits `sleep`), then do the database work (a worker thread). R-37, R-107.

    def begin_lookup(self, session_id: str) -> LookupAttempt:
        """Reserve an attempt, or refuse if the session is used up. The attempt says how long to
        hold the caller, and must be released exactly once, by whoever ends up holding it."""
        try:
            self.attempts.begin_attempt(session_id)
        except DomainError as error:
            raise from_domain(error) from error
        attempt = LookupAttempt(session_id, self.attempts)
        try:
            attempt.delay_seconds = self.attempts.delay_seconds(
                verified=self.grants.has_verified_grant(session_id)
            )
        except BaseException:
            attempt.release(failed=False)  # nothing ran: give the reservation back
            raise
        return attempt

    def finish_lookup(self, attempt: LookupAttempt, request: LookupIn) -> LookupOut:
        """Verify by code or by name plus date of birth, and issue a grant (R-32 to R-38)."""
        failed = False
        try:
            return self._match(attempt.session_id, request)
        except ApiError:
            failed = True  # the one ApiError here is the identical not-found answer
            raise
        finally:
            attempt.release(failed=failed)

    def _match(self, session_id: str, request: LookupIn) -> LookupOut:
        with self.store.begin(write=False) as uow:
            if request.code is not None:
                matches = match_code(uow.find_by_code(normalise_code(request.code)), request.code)
            else:
                assert request.name is not None
                assert request.date_of_birth is not None
                identity = PatientIdentity(name=request.name, date_of_birth=request.date_of_birth)
                matches = match_identity(
                    uow.find_by_patient_key(identity.key), request.name, request.date_of_birth
                )
            try:
                found = require_match(matches)
            except DomainError:
                raise not_found() from None
            # Only proof that came from outside the session earns the exemption from slowing: a
            # caller who books a throwaway slot and looks it up has proved nothing. (Session ids
            # are chosen by the client, so a caller with two ids can still earn it; production
            # would key on the client's address or device, A-02.)
            earned = any(uow.booked_by(a.id) != session_id for a in found)
            grant = self.grants.issue(session_id, frozenset(a.id for a in found), verified=earned)
            views = [self._view(uow, a) for a in found]
        return LookupOut(
            appointments=views, grant_expires_at=grant.expires_at.astimezone(self.config.zone)
        )

    def get(self, session_id: str, appointment_id: UUID) -> AppointmentOut:
        self._require_grant(session_id, appointment_id)
        with self.store.begin(write=False) as uow:
            return self._view(uow, self._load(uow, appointment_id))

    # ----- state changes (prepare = dry run, commit = real) ----------------

    def book(
        self, session_id: str, request: BookIn, *, dry_run: bool, key: str | None
    ) -> ActionOut:
        result = self._change(
            session_id,
            key,
            dry_run,
            {"op": "book", **request.model_dump(mode="json")},
            lambda uow: self._book(uow, session_id, request, dry_run),
        )
        if result.code is not None and not dry_run:
            self.grants.issue(session_id, frozenset({UUID(result.appointment.id)}), verified=False)
        return result

    def reschedule(
        self,
        session_id: str,
        appointment_id: UUID,
        request: RescheduleIn,
        *,
        dry_run: bool,
        key: str | None,
    ) -> ActionOut:
        self._require_grant(session_id, appointment_id)
        return self._change(
            session_id,
            key,
            dry_run,
            {"op": "reschedule", "id": str(appointment_id), **request.model_dump(mode="json")},
            lambda uow: self._reschedule(uow, session_id, appointment_id, request, dry_run),
        )

    def cancel(
        self, session_id: str, appointment_id: UUID, *, dry_run: bool, key: str | None
    ) -> ActionOut:
        self._require_grant(session_id, appointment_id)
        return self._change(
            session_id,
            key,
            dry_run,
            {"op": "cancel", "id": str(appointment_id)},
            lambda uow: self._simple(uow, session_id, appointment_id, "cancel", dry_run),
        )

    def confirm(
        self, session_id: str, appointment_id: UUID, *, dry_run: bool, key: str | None
    ) -> ActionOut:
        self._require_grant(session_id, appointment_id)
        return self._change(
            session_id,
            key,
            dry_run,
            {"op": "confirm", "id": str(appointment_id)},
            lambda uow: self._simple(uow, session_id, appointment_id, "confirm", dry_run),
        )

    def handoff(self, session_id: str, reason: str) -> HandoffOut:
        reference = self.reference_source()
        with self.store.begin(write=True) as uow:
            uow.add_handoff(reference, session_fingerprint(session_id), reason, self.clock.now())
        return HandoffOut(
            reference=reference,
            phone=self.config.phone,
            hours=describe_hours(self.config),
            message=f"A staff member will follow up. Quote reference {reference} if you call.",
        )

    def reconcile_with_seed(self) -> int:
        """Flag, never delete, active appointments that no longer fit the seed; return the count."""
        flagged = 0
        with self.store.begin(write=True) as uow:
            for appointment in uow.all_active():
                reason = self._fit_problem(appointment)
                uow.set_flag(appointment.id, reason)
                flagged += reason is not None
        return flagged

    # ----- internals ------------------------------------------------------

    def _fit_problem(self, appointment: Appointment) -> str | None:
        try:
            self.config.type_by_id(appointment.type_id)
        except UnknownAppointmentTypeError:
            return "appointment type no longer offered"
        problem = clinic_fit_error(self.config, self.settings, appointment.slot)
        return None if problem is None else f"no longer fits clinic hours: {problem.code}"

    def _require_grant(self, session_id: str, appointment_id: UUID) -> None:
        if not self.grants.covers(session_id, appointment_id):
            raise not_found()

    def _load(self, uow: UnitOfWork, appointment_id: UUID) -> Appointment:
        appointment = uow.get_appointment(appointment_id)
        if appointment is None:
            raise not_found()
        return appointment

    def _change(
        self,
        session_id: str,
        key: str | None,
        dry_run: bool,
        fingerprint: dict[str, object],
        action: Callable[[UnitOfWork], ActionOut],
    ) -> ActionOut:
        """Run `action` in one transaction; a repeated key replays the first result (R-97).

        The stored result is bound to a hash of the request, so reusing a key for a different
        request is an error instead of a silent replay of the wrong answer.
        """
        payload_hash = hashlib.sha256(
            json.dumps(fingerprint, sort_keys=True, default=str).encode()
        ).hexdigest()
        try:
            with self.store.begin(write=not dry_run) as uow:
                if key is not None and not dry_run:
                    stored = uow.get_idempotent(session_id, key)
                    if stored is not None:
                        if stored.payload_hash != payload_hash:
                            raise key_reused()
                        return ActionOut.model_validate_json(stored.body)
                result = action(uow)
                if key is not None and not dry_run:
                    uow.put_idempotent(
                        session_id,
                        key,
                        StoredResponse(payload_hash, 200, result.model_dump_json()),
                        self.clock.now(),
                    )
                return result
        except DomainError as error:
            raise from_domain(error) from error

    def _book(self, uow: UnitOfWork, session_id: str, request: BookIn, dry_run: bool) -> ActionOut:
        now = self.clock.now()
        today = now.astimezone(self.config.zone).date()
        if not EARLIEST_BIRTH <= request.date_of_birth <= today:
            raise invalid_request("date_of_birth is not a plausible date")
        appointment_type = self.config.type_by_id(request.type)
        identity = PatientIdentity(name=request.name, date_of_birth=request.date_of_birth)
        check_session_bookings(uow.count_session_bookings(session_id), self.settings)
        check_upcoming_limit(uow.find_by_patient_key(identity.key), now, self.settings)
        wanted = slot_for(self.config, request.type, request.start)
        nearby = uow.active_between(wanted.start, wanted.end)
        slot = check_slot(
            self.config, self.settings, request.type, request.start, now, nearby, patient=identity
        )
        appointment = Appointment(
            id=uuid4(),
            # A prepare shows a throwaway appointment; only a real booking draws from the source.
            code=new_confirmation_code() if dry_run else self._unused_code(uow),
            type_id=request.type,
            slot=slot,
            patient=identity,
        )
        if not dry_run:
            uow.add_appointment(appointment, session_id, now)
        summary = (
            f"Book a {appointment_type.name} on {describe_slot(self.config, slot)} "
            f"for {identity.name}."
        )
        return ActionOut(
            dry_run=dry_run,
            summary=summary,
            appointment=self._view(uow, appointment, persisted=not dry_run),
            code=None if dry_run else appointment.code,
        )

    def _reschedule(
        self,
        uow: UnitOfWork,
        session_id: str,
        appointment_id: UUID,
        request: RescheduleIn,
        dry_run: bool,
    ) -> ActionOut:
        now = self.clock.now()
        current = self._load(uow, appointment_id)
        lifecycle.ensure_not_started(current, now)
        type_id = request.type or current.type_id
        wanted = slot_for(self.config, current.type_id, request.start)
        if wanted == current.slot:
            raise same_time()
        nearby = uow.active_between(wanted.start, wanted.end)
        slot = check_slot(
            self.config,
            self.settings,
            current.type_id,
            request.start,
            now,
            nearby,
            patient=current.patient,
            exclude_id=current.id,
        )
        moved = lifecycle.reschedule(current, type_id, slot)
        if not dry_run:
            uow.save_appointment(moved, "rescheduled", session_id, now)
            uow.set_flag(moved.id, None)  # check_slot just re-validated it against today's facts
        name = self._type_name(current.type_id)
        summary = (
            f"Move your {name} from {describe_slot(self.config, current.slot)} "
            f"to {describe_slot(self.config, slot)}."
        )
        return ActionOut(dry_run=dry_run, summary=summary, appointment=self._view(uow, moved))

    def _simple(
        self,
        uow: UnitOfWork,
        session_id: str,
        appointment_id: UUID,
        action: str,
        dry_run: bool,
    ) -> ActionOut:
        now = self.clock.now()
        current = self._load(uow, appointment_id)
        lifecycle.ensure_not_started(current, now)
        changed = lifecycle.cancel(current) if action == "cancel" else lifecycle.confirm(current)
        if not dry_run:
            event = "cancelled" if action == "cancel" else "confirmed"
            uow.save_appointment(changed, event, session_id, now)
            if action == "cancel":
                uow.set_flag(changed.id, None)  # a cancelled appointment no longer needs attention
        name = self._type_name(current.type_id)
        when = describe_slot(self.config, current.slot)
        verb = "Cancel your" if action == "cancel" else "Confirm you will attend your"
        return ActionOut(
            dry_run=dry_run,
            summary=f"{verb} {name} on {when}.",
            appointment=self._view(uow, changed),
        )

    def _type_name(self, type_id: str) -> str:
        """A type dropped from the seed renders by id, so flagged appointments stay usable."""
        try:
            return self.config.type_by_id(type_id).name
        except UnknownAppointmentTypeError:
            return type_id

    def _unused_code(self, uow: UnitOfWork) -> str:
        for _ in range(10):
            code = self.code_source()
            if not uow.find_by_code(code):
                return code
        raise ApiError(500, "code_generation_failed", "Could not create a code.", "Try again.")

    def _slot_out(self, slot: Slot) -> SlotOut:
        zone = self.config.zone
        return SlotOut(
            start=slot.start.astimezone(zone),
            end=slot.end.astimezone(zone),
            description=describe_slot(self.config, slot),
        )

    def _view(
        self, uow: UnitOfWork, appointment: Appointment, *, persisted: bool = True
    ) -> AppointmentOut:
        zone = self.config.zone
        return AppointmentOut(
            id=str(appointment.id),
            type=appointment.type_id,
            type_name=self._type_name(appointment.type_id),
            start=appointment.slot.start.astimezone(zone),
            end=appointment.slot.end.astimezone(zone),
            description=describe_slot(self.config, appointment.slot),
            status=appointment.status.value,
            code_hint=appointment.code[-4:],
            patient_name=appointment.patient.name,
            flag=uow.flag_of(appointment.id) if persisted else None,
        )
