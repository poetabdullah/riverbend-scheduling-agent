"""Verification, confirmation codes, attempt limits and grants (R-32 to R-41, R-107, R-108)."""

from __future__ import annotations

import hmac
import math
import secrets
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


@dataclass
class GrantStore:
    """Short-lived, session-scoped permission to touch specific appointments (R-108)."""

    clock: Clock
    settings: Settings
    _grants: dict[str, Grant] = field(default_factory=dict)

    def issue(self, session_id: str, appointment_ids: frozenset[UUID]) -> Grant:
        """Add to any live grant for the session, so verifying twice keeps earlier access."""
        now = self.clock.now()
        live = self._live(session_id)
        merged = (live.appointment_ids if live else frozenset()) | appointment_ids
        grant = Grant(
            session_id=session_id,
            appointment_ids=merged,
            expires_at=now + timedelta(minutes=self.settings.grant_ttl_minutes),
        )
        self._grants[session_id] = grant
        return grant

    def covers(self, session_id: str, appointment_id: UUID) -> bool:
        grant = self._live(session_id)
        return grant is not None and appointment_id in grant.appointment_ids

    def has_grant(self, session_id: str) -> bool:
        return self._live(session_id) is not None

    def _live(self, session_id: str) -> Grant | None:
        grant = self._grants.get(session_id)
        if grant is not None and grant.expires_at <= self.clock.now():
            del self._grants[session_id]
            return None
        return grant


@dataclass
class AttemptTracker:
    """Failed-verification limits. Per session: cumulative, then refused (R-37). Across sessions:
    a progressive delay, never a refusal, and grant holders are exempt (R-107). No record is ever
    locked, so guessing cannot deny a real patient access (A-02)."""

    clock: Clock
    settings: Settings
    delay_step_seconds: float = 1.0
    max_delay_seconds: float = 30.0
    _session_failures: dict[str, int] = field(default_factory=dict)
    _recent: deque[datetime] = field(default_factory=deque)

    def ensure_session_open(self, session_id: str) -> None:
        if self._session_failures.get(session_id, 0) >= self.settings.session_attempt_limit:
            raise SessionBlockedError("too many failed verifications in this session")

    def record_failure(self, session_id: str) -> None:
        self._session_failures[session_id] = self._session_failures.get(session_id, 0) + 1
        self._recent.append(self.clock.now())

    def delay_seconds(self, *, has_grant: bool) -> float:
        if has_grant:
            return 0.0
        cutoff = self.clock.now() - timedelta(seconds=60)
        while self._recent and self._recent[0] <= cutoff:
            self._recent.popleft()
        excess = len(self._recent) - self.settings.global_failures_per_minute
        return min(self.max_delay_seconds, max(0, excess) * self.delay_step_seconds)
