"""Verification, confirmation codes, attempt limits and grants (R-32 to R-41, R-107, R-108)."""

from __future__ import annotations

import hashlib
import hmac
import math
import secrets
import threading
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from uuid import UUID

from riverbend.clock import Clock
from riverbend.domain.config import Settings
from riverbend.domain.errors import SessionBlockedError, VerificationFailedError
from riverbend.domain.types import Appointment, PatientIdentity

# Unambiguous alphabet (no I, L, O, U, or 0/1 lookalikes beyond digits): 32 symbols, 5 bits each.
CODE_ALPHABET = (
    "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # pragma: allowlist secret - a public alphabet, not a secret
)
CODE_LENGTH = 8
CODE_ENTROPY_BITS = CODE_LENGTH * math.log2(len(CODE_ALPHABET))  # 40 bits (A-03)


def new_confirmation_code(choice: Callable[[str], str] = secrets.choice) -> str:
    return "".join(choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


HANDOFF_REFERENCE_LENGTH = 6


def new_handoff_reference(choice: Callable[[str], str] = secrets.choice) -> str:
    """A reference the patient can quote to staff, for example HO-4KQ7ZM."""
    return f"HO-{new_confirmation_code(choice)[:HANDOFF_REFERENCE_LENGTH]}"


def session_fingerprint(session_id: str) -> str:
    """What may appear in logs and stored handoffs instead of the session id itself. The id acts
    as a bearer secret (it keys grants and limits), so it is never written out whole."""
    return "s-" + hashlib.sha256(session_id.encode()).hexdigest()[:12]


def normalise_code(code: str) -> str:
    """Case, spaces and hyphens do not matter: the code is shown as "SGPM-HB10" (R-147)."""
    return "".join(ch for ch in code.upper() if ch not in " -\t")


def match_code(appointments: Sequence[Appointment], code: str) -> list[Appointment]:
    """A code unlocks only the appointment it belongs to, and never a cancelled one (R-34, R-95)."""
    wanted = normalise_code(code).encode()
    return [a for a in appointments if a.active and hmac.compare_digest(a.code.encode(), wanted)]


def match_identity(
    appointments: Sequence[Appointment], name: str, date_of_birth: date
) -> list[Appointment]:
    """Active appointments whose name (trimmed, case-folded) and exact DOB match (R-36)."""
    key = PatientIdentity(name=name, date_of_birth=date_of_birth).key
    return [a for a in appointments if a.active and a.patient.key == key]


def require_match(matches: Sequence[Appointment]) -> list[Appointment]:
    """No match raises the one generic error, whatever the reason (R-38)."""
    if not matches:
        raise VerificationFailedError
    return list(matches)


@dataclass(frozen=True)
class Grant:
    session_id: str
    appointment_ids: frozenset[UUID]
    expires_at: datetime
    verified: bool  # earned by a successful lookup, not just by making a booking


@dataclass
class GrantStore:
    """Short-lived, session-scoped permission to touch specific appointments (R-108)."""

    clock: Clock
    settings: Settings
    _grants: dict[str, Grant] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def issue(self, session_id: str, appointment_ids: frozenset[UUID], *, verified: bool) -> Grant:
        """Add to any live grant for the session, so verifying twice keeps earlier access.

        `verified` is true only for a successful lookup. A booking gives access to the new
        appointment but is not proof of identity, so it earns no exemption from slowing (A-02).
        """
        with self._lock:
            live = self._live(session_id)
            grant = Grant(
                session_id=session_id,
                appointment_ids=(live.appointment_ids if live else frozenset()) | appointment_ids,
                expires_at=self.clock.now() + timedelta(minutes=self.settings.grant_ttl_minutes),
                verified=verified or (live is not None and live.verified),
            )
            self._grants[session_id] = grant
            return grant

    def covers(self, session_id: str, appointment_id: UUID) -> bool:
        with self._lock:
            grant = self._live(session_id)
            return grant is not None and appointment_id in grant.appointment_ids

    def has_verified_grant(self, session_id: str) -> bool:
        with self._lock:
            grant = self._live(session_id)
            return grant is not None and grant.verified

    def _live(self, session_id: str) -> Grant | None:
        grant = self._grants.get(session_id)
        if grant is not None and grant.expires_at <= self.clock.now():
            del self._grants[session_id]
            return None
        return grant


@dataclass
class AttemptTracker:
    """Failed-verification limits. Per session: cumulative, then refused (R-37). Across sessions:
    a progressive delay (capped, never a refusal) that sessions with a verified grant are exempt
    from (R-107). No record is ever locked, so guessing cannot deny a real patient access (A-02).

    An attempt is reserved before it runs and settled after, so several parallel guesses in one
    session cannot all slip past the limit before the first failure is recorded.
    """

    clock: Clock
    settings: Settings
    delay_step_seconds: float = 1.0
    max_delay_seconds: float = 30.0
    _session_failures: dict[str, int] = field(default_factory=dict)
    _in_flight: dict[str, int] = field(default_factory=dict)
    _recent: deque[datetime] = field(default_factory=deque)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def begin_attempt(self, session_id: str) -> None:
        """Reserve one attempt, or refuse if failures plus attempts in progress hit the limit."""
        with self._lock:
            used = self._session_failures.get(session_id, 0) + self._in_flight.get(session_id, 0)
            if used >= self.settings.session_attempt_limit:
                raise SessionBlockedError("too many failed verifications in this session")
            self._in_flight[session_id] = self._in_flight.get(session_id, 0) + 1

    def end_attempt(self, session_id: str, *, failed: bool) -> None:
        """Settle a reserved attempt. A success releases it; a failure counts, and never resets."""
        with self._lock:
            self._in_flight[session_id] -= 1
            if failed:
                self._session_failures[session_id] = self._session_failures.get(session_id, 0) + 1
                self._recent.append(self.clock.now())

    def delay_seconds(self, *, verified: bool) -> float:
        if verified:
            return 0.0
        with self._lock:
            cutoff = self.clock.now() - timedelta(seconds=60)
            while self._recent and self._recent[0] <= cutoff:
                self._recent.popleft()
            excess = len(self._recent) - self.settings.global_failures_per_minute
        return min(self.max_delay_seconds, max(0, excess) * self.delay_step_seconds)
