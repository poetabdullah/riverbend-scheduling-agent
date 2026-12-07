"""Conversation state lives in code, not in the model (R-135). The model only sees a summary."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time

from riverbend.agent.choice import resolve_choice

MAX_PATIENT_MESSAGES = 20  # enough to find the message that named an appointment
# How long a prepared action may wait for the patient's yes (PENDING_TTL_MINUTES). It also ends
# when the verification does: a pending action never outlives the grant it relies on (R-31).
DEFAULT_PENDING_TTL_MINUTES = 10


@dataclass
class SlotRef:
    handle: str
    type_id: str
    start: str  # ISO-8601 with offset, exactly as the API returned it
    description: str


@dataclass
class AppointmentRef:
    handle: str
    id: str
    type_name: str
    description: str
    status: str
    start: str  # ISO-8601 with offset in the hospital's zone; patient words are matched to it
    flag: str | None = None


@dataclass(frozen=True)
class SlotQuery:
    """The last availability search, so 'none of these work' can continue after it."""

    type_id: str
    from_date: date
    to_date: date
    weekdays: tuple[str, ...] = ()
    part_of_day: str | None = None
    after: time | None = None
    before: time | None = None


@dataclass
class Pending:
    action: str  # booking, reschedule, cancellation or confirmation
    method: str
    path: str
    body: dict[str, object] | None
    payload_hash: str
    read_back: str
    prepared_turn: int
    prepared_at: datetime
    expires_at: datetime  # the earlier of the TTL and the end of the verification
    idempotency_key: str  # unique per prepare, so re-booking the same slot later is a new commit

    @property
    def pending_id(self) -> str:
        return self.payload_hash[:12]


@dataclass
class ConversationState:
    session_id: str
    today: date
    zone_label: str = ""  # the zone abbreviation, for example "MST"
    turn: int = 0
    prepares: int = 0
    slots: dict[str, SlotRef] = field(default_factory=dict)
    appointments: dict[str, AppointmentRef] = field(default_factory=dict)
    verified: bool = False
    grant_expires_at: datetime | None = None  # when the API stops honouring this verification
    blocked: bool = False
    pending: Pending | None = None
    commit_allowed: bool = False
    last_query: SlotQuery | None = None
    flow: str | None = None
    choice_listed_turn: int | None = None  # when several appointments were first listed (R-22)
    choice_ids: frozenset[str] = frozenset()  # the active appointment ids that were listed
    patient_words: list[tuple[int, str]] = field(default_factory=list)  # (turn, text), bounded
    notes: list[str] = field(default_factory=list)

    def active_appointments(self) -> list[AppointmentRef]:
        return [r for r in self.appointments.values() if r.status != "cancelled"]

    def choice_needed(self) -> bool:
        """The patient holds several active appointments, so a change must name one (R-22)."""
        return len(self.active_appointments()) > 1

    def note_patient_text(self, text: str) -> None:
        self.patient_words.append((self.turn, text))
        del self.patient_words[:-MAX_PATIENT_MESSAGES]

    def spend_choice(self) -> None:
        """A change has been made: what the patient said before it no longer names the next one."""
        self.patient_words.clear()

    def patient_choice(self) -> str | None:
        """The appointment the patient's own words name: the newest message since they were
        listed that points to exactly one. None if no message does."""
        if not self.choice_needed():
            return None
        since = self.choice_listed_turn or 0
        active = self.active_appointments()
        for turn, text in reversed(self.patient_words):
            if turn < since:
                break
            if (handle := resolve_choice(text, active)) is not None:
                return handle
        return None

    def note_appointments(self) -> None:
        """Call after appointments are verified or booked: a new set of several means the patient
        must say which one they mean. Seeing the same set again does not ask again."""
        ids = frozenset(r.id for r in self.active_appointments())
        if len(ids) < 2:
            self.choice_listed_turn, self.choice_ids = None, frozenset()
        elif not ids <= self.choice_ids:
            self.choice_listed_turn, self.choice_ids = self.turn, ids

    def appointment_handle(self, appointment_id: str) -> str:
        for ref in self.appointments.values():
            if ref.id == appointment_id:
                return ref.handle
        return f"a{len(self.appointments) + 1}"

    def verification_expired(self, now: datetime) -> bool:
        """The patient was verified, but the API's grant has run out, so it would refuse them."""
        return self.verified and self.grant_expires_at is not None and now >= self.grant_expires_at

    def summary(self, now: datetime) -> str:
        """A compact picture of where the conversation stands, placed after the cached prefix."""
        lines = [
            f"Today is {self.today:%A} {self.today.day} {self.today:%B %Y} ({self.zone_label})."
        ]
        if self.blocked:
            lines.append("Verification is blocked for this session: offer a staff handoff.")
        elif self.verification_expired(now):
            lines.append(
                "Verification has expired: ask for the name and date of birth, or the "
                "confirmation code, and verify again before changing anything."
            )
        elif self.appointments:
            known = "; ".join(
                f"{r.handle} {r.type_name}, {r.description}, {r.status}"
                for r in self.appointments.values()
            )
            lines.append(f"Verified. Appointments: {known}.")
        else:
            lines.append("Not verified yet." if not self.verified else "Verified, no appointments.")
        if self.choice_needed():
            handles = ", ".join(r.handle for r in self.active_appointments())
            chosen = self.patient_choice()
            lines.append(
                f"The patient has several appointments ({handles}); their words point to {chosen}."
                if chosen
                else f"The patient has several appointments ({handles}): ask which one they mean "
                "before preparing a change."
            )
        if self.slots:
            offered = "; ".join(f"{s.handle} {s.description}" for s in self.slots.values())
            lines.append(f"Slots offered: {offered}.")
        if self.pending is not None:
            # Only code-controlled values go in the summary, never text a patient typed.
            lines.append(
                f"Pending {self.pending.action} (pending_id {self.pending.pending_id}) "
                "awaiting the patient's yes to the read-back you gave."
            )
        else:
            lines.append("Nothing pending.")
        lines.extend(self.notes)
        return "\n".join(lines)
