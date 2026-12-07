"""Conversation state lives in code, not in the model (R-135). The model only sees a summary."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time

PENDING_TTL_MINUTES = 10  # never longer than the API's verification grant (15 by default)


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
    identity: dict[str, str] | None = None  # name and date of birth, as the patient gave them
    verified: bool = False
    blocked: bool = False
    pending: Pending | None = None
    commit_allowed: bool = False
    last_query: SlotQuery | None = None
    flow: str | None = None
    notes: list[str] = field(default_factory=list)

    def appointment_handle(self, appointment_id: str) -> str:
        for ref in self.appointments.values():
            if ref.id == appointment_id:
                return ref.handle
        return f"a{len(self.appointments) + 1}"

    def summary(self) -> str:
        """A compact picture of where the conversation stands, placed after the cached prefix."""
        lines = [
            f"Today is {self.today:%A} {self.today.day} {self.today:%B %Y} ({self.zone_label})."
        ]
        if self.blocked:
            lines.append("Verification is blocked for this session: offer a staff handoff.")
        elif self.appointments:
            known = "; ".join(
                f"{r.handle} {r.type_name}, {r.description}, {r.status}"
                for r in self.appointments.values()
            )
            lines.append(f"Verified. Appointments: {known}.")
        else:
            lines.append("Not verified yet." if not self.verified else "Verified, no appointments.")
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
