"""One error shape for every route: {code, message, next_step} (R-61, R-38, A-18)."""

from __future__ import annotations

from pydantic import BaseModel

from riverbend.domain.errors import (
    AppointmentStartedError,
    DomainError,
    InvalidTransitionError,
    SessionBlockedError,
    SessionBookingLimitError,
    SlotRuleError,
    SlotUnavailableError,
    TooManyUpcomingError,
    TypeChangeError,
    UnknownAppointmentTypeError,
)

OFFER_SLOTS = "Ask for availability again and offer only the slots it returns."
HANDOFF = "Offer to hand the patient to clinic staff."


class ErrorBody(BaseModel):
    code: str
    message: str
    next_step: str


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, next_step: str) -> None:
        super().__init__(message)
        self.status = status
        self.body = ErrorBody(code=code, message=message, next_step=next_step)


def not_found() -> ApiError:
    """The single response for unknown records, wrong details and missing grants (R-38, R-108)."""
    return ApiError(
        404,
        "not_found",
        "No matching appointment was found.",
        "Ask the patient to check their details or confirmation code, or offer a handoff.",
    )


def invalid_request(message: str) -> ApiError:
    return ApiError(422, "invalid_request", message, "Correct the request and try again.")


def key_reused() -> ApiError:
    return ApiError(
        409,
        "idempotency_key_reused",
        "That Idempotency-Key was already used for a different request.",
        "Use a new key for a new request, or repeat the original request unchanged.",
    )


def same_time() -> ApiError:
    return ApiError(
        409,
        "same_time",
        "The appointment is already at that time.",
        "Ask which different time the patient wants.",
    )


def from_domain(error: DomainError) -> ApiError:
    """Map a domain error to its HTTP status and a next step the agent can follow."""
    message = str(error)
    if isinstance(error, SlotUnavailableError):
        return ApiError(409, error.code, message, OFFER_SLOTS)
    if isinstance(error, SlotRuleError):
        return ApiError(422, error.code, message, OFFER_SLOTS)
    if isinstance(error, TypeChangeError):
        return ApiError(
            409,
            error.code,
            message,
            "Explain that this needs a cancellation plus a new booking.",
        )
    if isinstance(error, SessionBlockedError | SessionBookingLimitError):
        return ApiError(429, error.code, message, HANDOFF)
    if isinstance(error, TooManyUpcomingError):
        return ApiError(
            409,
            error.code,
            message,
            "Tell the patient plainly they already have the maximum upcoming appointments, then "
            "offer to cancel or reschedule one (after verification) or hand off to staff.",
        )
    if isinstance(error, InvalidTransitionError | AppointmentStartedError):
        return ApiError(409, error.code, message, "Explain what state the appointment is in.")
    if isinstance(error, UnknownAppointmentTypeError):
        return invalid_request(message)
    return ApiError(500, error.code, message, HANDOFF)
