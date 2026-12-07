"""Codes, identity matching, attempt limits and grants (R-32 to R-41, R-107, R-108)."""

import math
import string
from collections.abc import Callable
from datetime import date, datetime, timedelta
from uuid import uuid4

import pytest

from riverbend.clock import FixedClock
from riverbend.domain.config import Settings
from riverbend.domain.errors import SessionBlockedError, VerificationFailedError
from riverbend.domain.types import Appointment, Status
from riverbend.domain.verification import (
    CODE_ALPHABET,
    CODE_ENTROPY_BITS,
    CODE_LENGTH,
    AttemptTracker,
    GrantStore,
    match_code,
    match_identity,
    new_confirmation_code,
    normalise_code,
    require_match,
)

MakeAppointment = Callable[..., Appointment]
START = datetime.fromisoformat("2026-12-08T09:00:00-07:00")
T0 = datetime.fromisoformat("2026-12-07T08:00:00+00:00")


class MutableClock:
    def __init__(self, instant: datetime) -> None:
        self.instant = instant

    def now(self) -> datetime:
        return self.instant


def test_codes_use_the_unambiguous_alphabet_and_state_their_entropy() -> None:
    code = new_confirmation_code()
    assert len(code) == CODE_LENGTH == 8
    assert set(code) <= set(CODE_ALPHABET)
    assert len(CODE_ALPHABET) == len(set(CODE_ALPHABET)) == 32
    assert not set("ILOU") & set(CODE_ALPHABET)
    assert set(CODE_ALPHABET) <= set(string.digits + string.ascii_uppercase)
    assert math.isclose(CODE_ENTROPY_BITS, 40.0)


def test_codes_draw_from_the_injected_chooser() -> None:
    assert new_confirmation_code(lambda alphabet: alphabet[0]) == CODE_ALPHABET[0] * CODE_LENGTH


def test_hyphens_spaces_and_case_do_not_matter_in_a_code(make_appointment: MakeAppointment) -> None:
    mine = make_appointment(START, code="SGPMHB10")
    assert normalise_code(" sgpm-hb 10 ") == "SGPMHB10"
    assert match_code([mine], "SGPM-HB10") == [mine]
    assert match_code([mine], "sgpm hb10") == [mine]


def test_a_code_matches_only_its_own_appointment_ignoring_case_and_padding(
    make_appointment: MakeAppointment,
) -> None:
    mine = make_appointment(START, code="ABCD2345")
    other = make_appointment(START, code="WXYZ6789", name="Pat Two")
    assert match_code([mine, other], " abcd2345 ") == [mine]
    assert match_code([mine, other], "ABCD2346") == []


def test_cancelled_appointments_never_match(make_appointment: MakeAppointment) -> None:
    cancelled = make_appointment(START, code="ABCD2345", status=Status.CANCELLED)
    assert match_code([cancelled], "ABCD2345") == []
    assert (
        match_identity([cancelled], cancelled.patient.name, cancelled.patient.date_of_birth) == []
    )


def test_identity_matches_name_after_trim_and_casefold_with_exact_dob(
    make_appointment: MakeAppointment,
) -> None:
    mine = make_appointment(START, name="Alex  Doe", dob=date(1990, 1, 2))
    again = make_appointment(START + timedelta(days=1), name="alex doe", dob=date(1990, 1, 2))
    stranger = make_appointment(START, name="Alex Doe", dob=date(1990, 1, 3))
    assert match_identity([mine, again, stranger], "  ALEX DOE ", date(1990, 1, 2)) == [mine, again]
    assert match_identity([mine], "Alex Doe", date(1990, 2, 1)) == []
    assert match_identity([mine], "Alexa Doe", date(1990, 1, 2)) == []


def test_not_found_and_wrong_details_raise_the_identical_error(
    make_appointment: MakeAppointment,
) -> None:
    mine = make_appointment(START, code="ABCD2345")
    errors = []
    for matches in (
        match_code([mine], "ZZZZ2345"),
        match_identity([mine], "Nobody", date(1980, 1, 1)),
    ):
        with pytest.raises(VerificationFailedError) as error:
            require_match(matches)
        errors.append(error.value)
    first, second = errors
    assert (type(first), first.code, first.args) == (type(second), second.code, second.args)
    assert vars(first) == vars(second) == {}  # no per-reason state could tell the paths apart
    assert require_match([mine]) == [mine]


def test_three_failures_block_that_session_only_and_nothing_resets_the_count() -> None:
    tracker = AttemptTracker(MutableClock(T0), Settings())
    for _ in range(2):
        tracker.ensure_session_open("a")
        tracker.record_failure("a")
    tracker.ensure_session_open("a")
    tracker.record_failure("a")
    with pytest.raises(SessionBlockedError) as error:
        tracker.ensure_session_open("a")
    assert error.value.code == "session_blocked"
    tracker.ensure_session_open("b")  # another session is unaffected


def test_global_failures_add_a_progressive_delay_never_a_refusal() -> None:
    clock = MutableClock(T0)
    tracker = AttemptTracker(clock, Settings(global_failures_per_minute=3), delay_step_seconds=2.0)
    for index in range(3):
        tracker.record_failure(f"s{index}")
    assert tracker.delay_seconds(has_grant=False) == 0.0  # at the limit, not over it
    tracker.record_failure("s3")
    assert tracker.delay_seconds(has_grant=False) == 2.0
    tracker.record_failure("s4")
    assert tracker.delay_seconds(has_grant=False) == 4.0
    tracker.ensure_session_open("s4")  # still allowed to try: a delay, not a block
    assert tracker.delay_seconds(has_grant=True) == 0.0
    clock.instant = T0 + timedelta(seconds=61)
    assert tracker.delay_seconds(has_grant=False) == 0.0


def test_the_delay_is_capped() -> None:
    tracker = AttemptTracker(
        MutableClock(T0),
        Settings(global_failures_per_minute=1),
        delay_step_seconds=10.0,
        max_delay_seconds=15.0,
    )
    for index in range(5):
        tracker.record_failure(f"s{index}")
    assert tracker.delay_seconds(has_grant=False) == 15.0


def test_grants_cover_only_listed_ids_for_their_session_until_they_expire() -> None:
    clock = MutableClock(T0)
    store = GrantStore(clock, Settings(grant_ttl_minutes=15))
    mine, other = uuid4(), uuid4()
    grant = store.issue("s1", frozenset({mine}))
    assert grant.expires_at == T0 + timedelta(minutes=15)
    assert store.covers("s1", mine)
    assert store.has_grant("s1")
    assert not store.covers("s1", other)
    assert not store.covers("s2", mine)
    assert not store.has_grant("s2")
    clock.instant = T0 + timedelta(minutes=15)
    assert not store.covers("s1", mine)
    assert not store.has_grant("s1")


def test_verifying_again_extends_access_without_dropping_earlier_ids() -> None:
    clock = MutableClock(T0)
    store = GrantStore(clock, Settings(grant_ttl_minutes=15))
    first, second = uuid4(), uuid4()
    store.issue("s1", frozenset({first}))
    clock.instant = T0 + timedelta(minutes=10)
    renewed = store.issue("s1", frozenset({second}))
    assert renewed.expires_at == T0 + timedelta(minutes=25)
    assert store.covers("s1", first)
    assert store.covers("s1", second)
    clock.instant = T0 + timedelta(minutes=30)
    store.issue("s1", frozenset({second}))
    assert not store.covers("s1", first)  # the expired grant did not carry over


def test_fixed_clock_works_as_the_clock_for_trackers() -> None:
    tracker = AttemptTracker(FixedClock(T0), Settings())
    tracker.record_failure("a")
    assert tracker.delay_seconds(has_grant=False) == 0.0
