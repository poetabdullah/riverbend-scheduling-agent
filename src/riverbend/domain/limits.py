"""Anti-hoarding limits (A-15): a patient and a session may not hold unlimited bookings."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from riverbend.domain.config import Settings
from riverbend.domain.errors import SessionBookingLimitError, TooManyUpcomingError
from riverbend.domain.types import Appointment


def check_upcoming_limit(
    patient_appointments: Sequence[Appointment], now: datetime, settings: Settings
) -> None:
    """Raise if the patient already holds the maximum number of active future appointments."""
    upcoming = sum(1 for a in patient_appointments if a.active and a.slot.start > now)
    if upcoming >= settings.max_upcoming_per_patient:
        raise TooManyUpcomingError("the patient already has the maximum upcoming appointments")


def check_session_bookings(bookings_in_session: int, settings: Settings) -> None:
    """Cancelled bookings still count: the limit is about attempts, not holdings."""
    if bookings_in_session >= settings.max_bookings_per_session:
        raise SessionBookingLimitError("this session has reached its booking limit")
