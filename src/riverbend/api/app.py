"""The mock scheduling API (R-61). Routes are thin: every rule lives in the domain layer."""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import weakref
from collections.abc import Awaitable, Callable
from datetime import date, time
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from riverbend.clock import Clock, SystemClock
from riverbend.domain.config import Settings, load_seed
from riverbend.domain.scheduling import PartOfDay, SlotFilter
from riverbend.domain.verification import (
    AttemptTracker,
    GrantStore,
    new_confirmation_code,
    new_handoff_reference,
)
from riverbend.storage.engine import MEMORY_URL, file_url, make_engine, migrate
from riverbend.storage.repository import Store
from riverbend.storage.sql import SqlStore

from .env import db_path_from_env, seed_path_from_env, settings_from_env
from .errors import ApiError, ErrorBody, invalid_request
from .schemas import (
    ActionOut,
    AppointmentOut,
    AppointmentTypeOut,
    AvailabilityOut,
    BookIn,
    ClinicInfoOut,
    HandoffIn,
    HandoffOut,
    IdempotencyKey,
    InsuranceOut,
    LookupIn,
    LookupOut,
    RescheduleIn,
    SessionId,
    Weekday,
)
from .service import Service

Session = Annotated[SessionId, Header(alias="X-Session-Id", description="Caller's session id")]
Idempotency = Annotated[
    IdempotencyKey | None,
    Header(alias="Idempotency-Key", description="Repeat a commit safely; same key, same result"),
]
DryRun = Annotated[bool, Query(description="Prepare only: validate and read back, change nothing")]
ERRORS: dict[int | str, dict[str, object]] = {
    status: {"model": ErrorBody} for status in (400, 404, 409, 422, 429)
}


def build_service(
    *,
    store: Store,
    clock: Clock,
    settings: Settings,
    seed_path: Path,
    sleep: Callable[[float], Awaitable[None]],
    code_source: Callable[[], str] = new_confirmation_code,
    reference_source: Callable[[], str] = new_handoff_reference,
) -> Service:
    config = load_seed(seed_path)
    service = Service(
        config=config,
        settings=settings,
        store=store,
        clock=clock,
        grants=GrantStore(clock, settings),
        attempts=AttemptTracker(clock, settings),
        sleep=sleep,
        code_source=code_source,
        reference_source=reference_source,
    )
    service.reconcile_with_seed()
    return service


# FastAPI and Pydantic build their schemas lazily and not thread-safely, so apps are built one at a
# time even when several threads (such as parallel eval runs) ask for one.
_BUILD_LOCK = threading.Lock()


def _build_app(  # noqa: C901 - one function registering the documented routes
    *,
    db_url: str | None = None,
    clock: Clock | None = None,
    settings: Settings | None = None,
    seed_path: Path | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    code_source: Callable[[], str] = new_confirmation_code,
    reference_source: Callable[[], str] = new_handoff_reference,
) -> FastAPI:
    """Build the API. Defaults come from the environment; tests pass an in-memory database."""
    environ = os.environ
    if db_url is None:
        path = db_path_from_env(environ)
        path.parent.mkdir(parents=True, exist_ok=True)
        db_url = file_url(path)
    engine = make_engine(db_url or MEMORY_URL)
    migrate(engine)
    service = build_service(
        store=SqlStore(engine),
        clock=clock or SystemClock(),
        settings=settings or settings_from_env(environ),
        seed_path=seed_path or seed_path_from_env(environ),
        sleep=sleep,
        code_source=code_source,
        reference_source=reference_source,
    )
    app = FastAPI(title="Riverbend scheduling API", version="1.0.0")
    app.state.service = service
    app.state.engine = engine
    weakref.finalize(app, engine.dispose)  # close the shared in-memory connection cleanly

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, error: ApiError) -> JSONResponse:
        return JSONResponse(error.body.model_dump(), status_code=error.status)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        first = error.errors()[0]
        where = ".".join(
            str(part) for part in first["loc"] if part not in ("body", "query", "header")
        )
        body = ErrorBody(
            code="invalid_request",
            message=f"{where}: {first['msg']}" if where else str(first["msg"]),
            next_step="Correct the request and try again.",
        )
        return JSONResponse(body.model_dump(), status_code=422)

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, error: Exception) -> JSONResponse:
        """Whatever was not foreseen still answers in the one error shape, and is logged."""
        logging.getLogger("riverbend.api").error("unhandled error", exc_info=error)
        body = ErrorBody(
            code="internal_error",
            message="Something went wrong on our side.",
            next_step="Apologise and offer to hand the patient to clinic staff.",
        )
        return JSONResponse(body.model_dump(), status_code=500)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, error: StarletteHTTPException) -> JSONResponse:
        code = "not_found" if error.status_code == 404 else "invalid_request"
        body = ErrorBody(code=code, message=str(error.detail), next_step="Check the request.")
        return JSONResponse(body.model_dump(), status_code=error.status_code, headers=error.headers)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/appointment-types", response_model=list[AppointmentTypeOut])
    def appointment_types() -> list[AppointmentTypeOut]:
        return service.types()

    @app.get("/availability", response_model=AvailabilityOut, responses=ERRORS)
    def availability(
        type: Annotated[str, Query(max_length=64)],
        from_date: Annotated[date, Query(alias="from")],
        to_date: Annotated[date, Query(alias="to")],
        limit: Annotated[int, Query(ge=1, le=20)] = 5,
        part_of_day: PartOfDay | None = None,
        weekdays: Annotated[list[Weekday] | None, Query()] = None,
        after: Annotated[str | None, Query(pattern=r"^\d{2}:\d{2}$")] = None,
        before: Annotated[str | None, Query(pattern=r"^\d{2}:\d{2}$")] = None,
        spread: Annotated[bool, Query(description="Spread over days and times")] = False,
    ) -> AvailabilityOut:
        wanted = SlotFilter(
            part_of_day=part_of_day,
            weekdays=frozenset(weekdays or []),
            after=_clock_time(after),
            before=_clock_time(before),
            limit=limit,
            spread=spread,
        )
        return service.availability(type, from_date, to_date, wanted)

    @app.post("/appointments", response_model=ActionOut, status_code=200, responses=ERRORS)
    def book(
        body: BookIn, session: Session, key: Idempotency = None, dry_run: DryRun = False
    ) -> ActionOut:
        return service.book(session, body, dry_run=dry_run, key=key)

    @app.post("/appointment-lookup", response_model=LookupOut, responses=ERRORS)
    async def lookup(body: LookupIn, session: Session) -> LookupOut:
        attempt = service.begin_lookup(session)
        try:
            await service.sleep(attempt.delay_seconds)  # a delay under attack holds no thread
            return await run_in_threadpool(service.finish_lookup, attempt, body)
        except BaseException:  # cancelled at any point, or the lookup raised
            attempt.release(failed=False)  # a no-op if finish_lookup already settled it
            raise

    @app.get("/appointments/{appointment_id}", response_model=AppointmentOut, responses=ERRORS)
    def get_appointment(appointment_id: UUID, session: Session) -> AppointmentOut:
        return service.get(session, appointment_id)

    @app.patch("/appointments/{appointment_id}", response_model=ActionOut, responses=ERRORS)
    def reschedule(
        appointment_id: UUID,
        body: RescheduleIn,
        session: Session,
        key: Idempotency = None,
        dry_run: DryRun = False,
    ) -> ActionOut:
        return service.reschedule(session, appointment_id, body, dry_run=dry_run, key=key)

    @app.delete("/appointments/{appointment_id}", response_model=ActionOut, responses=ERRORS)
    def cancel(
        appointment_id: UUID, session: Session, key: Idempotency = None, dry_run: DryRun = False
    ) -> ActionOut:
        return service.cancel(session, appointment_id, dry_run=dry_run, key=key)

    @app.post("/appointments/{appointment_id}/confirm", response_model=ActionOut, responses=ERRORS)
    def confirm(
        appointment_id: UUID, session: Session, key: Idempotency = None, dry_run: DryRun = False
    ) -> ActionOut:
        return service.confirm(session, appointment_id, dry_run=dry_run, key=key)

    @app.get("/insurance", response_model=InsuranceOut)
    def insurance(plan: Annotated[str, Query(min_length=1, max_length=100)]) -> InsuranceOut:
        return service.insurance(plan)

    @app.get("/clinic-info", response_model=ClinicInfoOut)
    def clinic_info() -> ClinicInfoOut:
        return service.clinic_info()

    @app.post("/handoff", response_model=HandoffOut, responses=ERRORS)
    def handoff(body: HandoffIn, session: Session) -> HandoffOut:
        return service.handoff(session, body.reason)

    return app


def _clock_time(value: str | None) -> time | None:
    if value is None:
        return None
    try:
        return time.fromisoformat(value)
    except ValueError:
        raise invalid_request(f"{value!r} is not a valid HH:MM time") from None


def create_app(
    *,
    db_url: str | None = None,
    clock: Clock | None = None,
    settings: Settings | None = None,
    seed_path: Path | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    code_source: Callable[[], str] = new_confirmation_code,
    reference_source: Callable[[], str] = new_handoff_reference,
) -> FastAPI:
    """Build the API. Defaults come from the environment; tests pass an in-memory database.

    `code_source` and `reference_source` are for offline replays only (R-154)."""
    with _BUILD_LOCK:
        return _build_app(
            db_url=db_url,
            clock=clock,
            settings=settings,
            seed_path=seed_path,
            sleep=sleep,
            code_source=code_source,
            reference_source=reference_source,
        )
