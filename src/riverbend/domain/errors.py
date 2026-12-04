"""Domain errors. Every error carries a stable string `code` that the API exposes (R-91, R-38)."""

from __future__ import annotations


class DomainError(Exception):
    """Base class: `code` is stable and machine-readable; the message is for humans and logs."""

    code = "domain_error"

    def __init__(self, message: str = "") -> None:
        super().__init__(message or self.code)


class SlotRuleError(DomainError):
    """A requested slot breaks a scheduling rule (R-13 to R-16)."""

    code = "slot_rule_violation"


class SlotInPastError(SlotRuleError):
    code = "slot_in_past"


class InsufficientNoticeError(SlotRuleError):
    code = "insufficient_notice"


class BeyondBookingWindowError(SlotRuleError):
    code = "beyond_booking_window"


class ClosedDateError(SlotRuleError):
    code = "closed_date"


class OutsideOfficeHoursError(SlotRuleError):
    code = "outside_office_hours"


class OffGridError(SlotRuleError):
    code = "off_grid"


class SlotUnavailableError(SlotRuleError):
    """Capacity is full or the patient already holds an overlapping appointment (R-14)."""

    code = "slot_unavailable"


class UnknownAppointmentTypeError(DomainError):
    code = "unknown_appointment_type"


class TypeChangeError(DomainError):
    code = "type_change_not_allowed"


class AppointmentStartedError(DomainError):
    """The appointment has already started, so it can no longer be changed."""

    code = "appointment_in_past"


class InvalidTransitionError(DomainError):
    code = "invalid_transition"


class VerificationFailedError(DomainError):
    """Not found and wrong details are deliberately the same error (R-38)."""

    code = "verification_failed"

    def __init__(self) -> None:
        super().__init__("We could not verify those details.")


class SessionBlockedError(DomainError):
    """The session used up its verification attempts (R-37); records are never locked."""

    code = "session_blocked"


class TooManyUpcomingError(DomainError):
    """The patient already holds the maximum number of upcoming appointments (anti-hoarding)."""

    code = "too_many_upcoming_appointments"


class SessionBookingLimitError(DomainError):
    """This session has made its maximum number of bookings (anti-hoarding)."""

    code = "session_booking_limit"
