"""Persistence, atomic booking under concurrency, migrations, history and seed changes (A-17)."""

import json
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from riverbend.api.errors import ApiError
from riverbend.api.schemas import BookIn
from riverbend.domain.config import Settings
from riverbend.storage.engine import MEMORY_URL, file_url, make_engine, migrate
from riverbend.storage.models import AppointmentEventRow, Base, UtcDateTime
from tests.contract.conftest import SEED, START_OF_WEEK, Api, MutableClock

MakeApi = Callable[..., Api]


def test_data_survives_a_restart(make_api: MakeApi, tmp_path: Path) -> None:
    db = file_url(tmp_path / "riverbend.db")
    first = make_api(db_url=db)
    type_id = first.clinic.types[0].id
    start = first.slots(type_id)[0]["start"]
    booked = first.book("session-one-aaaa", start, type_id).json()
    del first  # the "server" goes away; only the database file remains
    second = make_api(db_url=db)
    found = second.client.post(
        "/appointment-lookup",
        json={"name": "Alex Doe", "date_of_birth": "1990-01-02"},
        headers=second.headers("session-two-bbbb"),
    )
    assert [a["id"] for a in found.json()["appointments"]] == [booked["appointment"]["id"]]
    assert second.slots(type_id)[0]["start"] != start  # the slot is still taken


def test_the_last_place_cannot_be_taken_twice_by_concurrent_writers(
    make_api: MakeApi, tmp_path: Path
) -> None:
    db = file_url(tmp_path / "riverbend.db")
    apis = [make_api(db_url=db) for _ in range(8)]  # eight independent connections, one file
    type_id = apis[0].clinic.types[0].id
    start = datetime.fromisoformat(apis[0].slots(type_id)[0]["start"])
    barrier = threading.Barrier(len(apis))

    def attempt(index: int) -> str:
        service = apis[index].app.state.service
        request = BookIn(
            type=type_id, start=start, name=f"Patient {index}", date_of_birth="1990-01-02"
        )
        barrier.wait()
        try:
            service.book(f"racer-session-{index:03d}", request, dry_run=False, key=None)
        except ApiError as error:
            return error.body.code
        return "booked"

    with ThreadPoolExecutor(max_workers=len(apis)) as pool:
        outcomes = list(pool.map(attempt, range(len(apis))))
    assert outcomes.count("booked") == 1
    assert set(outcomes) == {"booked", "slot_unavailable"}


def test_every_state_change_is_recorded_with_a_timestamp(api: Api) -> None:
    type_id = api.clinic.types[0].id
    slots = api.slots(type_id, 6)
    booked = api.book("session-one-aaaa", slots[0]["start"], type_id).json()
    url = f"/appointments/{booked['appointment']['id']}"
    headers = api.headers("session-one-aaaa")
    api.clock.advance(minutes=4)
    api.client.post(f"{url}/confirm", headers=headers)
    api.clock.advance(minutes=4)
    api.client.patch(url, json={"start": slots[3]["start"]}, headers=headers)
    api.clock.advance(minutes=4)
    api.client.delete(url, headers=headers)
    with Session(api.app.state.engine) as db:
        history = db.scalars(
            select(AppointmentEventRow)
            .where(AppointmentEventRow.appointment_id == booked["appointment"]["id"])
            .order_by(AppointmentEventRow.id)
        ).all()
    assert [h.event for h in history] == ["booked", "confirmed", "rescheduled", "cancelled"]
    assert [h.to_status for h in history] == ["booked", "confirmed", "booked", "cancelled"]
    assert [h.at for h in history] == sorted({h.at for h in history})
    assert history[0].at == START_OF_WEEK
    assert {h.session_id for h in history} == {"session-one-aaaa"}


def test_a_returning_patient_links_across_visits(api: Api) -> None:
    type_id = api.clinic.types[0].id
    slots = api.slots(type_id, 12)
    api.book("session-one-aaaa", slots[0]["start"], type_id, name="Alex  Doe")
    api.book("session-two-bbbb", slots[6]["start"], type_id, name="alex doe")
    found = api.client.post(
        "/appointment-lookup",
        json={"name": "ALEX DOE", "date_of_birth": "1990-01-02"},
        headers=api.headers("session-three-cc"),
    )
    assert len(found.json()["appointments"]) == 2
    engine = api.app.state.service.store._engine  # one patient row, however it was spelled
    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT COUNT(*) FROM patients").scalar() == 1


def test_appointments_that_no_longer_fit_after_a_seed_change_are_flagged_not_deleted(
    make_api: MakeApi, tmp_path: Path
) -> None:
    db = file_url(tmp_path / "riverbend.db")
    first = make_api(db_url=db)
    type_id = first.clinic.types[0].id
    booked = first.book("session-one-aaaa", first.slots(type_id)[0]["start"], type_id).json()
    weekday = datetime.fromisoformat(booked["appointment"]["start"]).strftime("%A").lower()
    changed = json.loads(SEED.read_text())
    changed["officeHours"][weekday] = None  # the clinic stops opening on that weekday
    new_seed = tmp_path / "seed.json"
    new_seed.write_text(json.dumps(changed))
    second = make_api(db_url=db, seed=new_seed)
    appointment_id = booked["appointment"]["id"]
    second.client.post(
        "/appointment-lookup",
        json={"code": booked["code"]},
        headers=second.headers("session-two-bbbb"),
    )
    flagged = second.client.get(
        f"/appointments/{appointment_id}", headers=second.headers("session-two-bbbb")
    ).json()
    assert flagged["status"] == "booked"
    assert "no longer fits" in flagged["flag"]
    third = make_api(db_url=db)  # the original facts are back: the flag clears
    third.client.post(
        "/appointment-lookup",
        json={"code": booked["code"]},
        headers=third.headers("session-three-cc"),
    )
    cleared = third.client.get(
        f"/appointments/{appointment_id}", headers=third.headers("session-three-cc")
    ).json()
    assert cleared["flag"] is None


def test_an_appointment_type_removed_from_the_seed_is_flagged(
    make_api: MakeApi, tmp_path: Path
) -> None:
    db = file_url(tmp_path / "riverbend.db")
    first = make_api(db_url=db)
    type_id = first.clinic.types[1].id
    booked = first.book("session-one-aaaa", first.slots(type_id)[0]["start"], type_id).json()
    changed = json.loads(SEED.read_text())
    changed["appointmentTypes"] = [t for t in changed["appointmentTypes"] if t["id"] != type_id]
    new_seed = tmp_path / "seed.json"
    new_seed.write_text(json.dumps(changed))
    service = make_api(db_url=db, seed=new_seed).app.state.service
    with service.store.begin(write=False) as uow:
        assert (
            uow.flag_of(UUID(booked["appointment"]["id"])) == "appointment type no longer offered"
        )


def test_the_migration_matches_the_models_exactly() -> None:
    engine = make_engine(MEMORY_URL)
    migrate(engine)
    with engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    tables = set(inspect(engine).get_table_names())
    engine.dispose()
    assert tables == {*Base.metadata.tables, "alembic_version"}


def test_utc_datetimes_round_trip_and_naive_ones_are_refused() -> None:
    column = UtcDateTime()
    dialect: Any = create_engine("sqlite://").dialect
    local = datetime.fromisoformat("2026-12-08T09:00:00-07:00")
    stored = column.process_bind_param(local, dialect)
    assert stored == datetime(2026, 12, 8, 16, 0)  # noqa: DTZ001 - the naive UTC form SQLite keeps
    assert column.process_result_value(stored, dialect) == local
    assert column.process_result_value(stored, dialect).tzinfo is UTC  # type: ignore[union-attr]
    assert column.process_bind_param(None, dialect) is None
    assert column.process_result_value(None, dialect) is None
    with pytest.raises(ValueError, match="naive"):
        column.process_bind_param(datetime(2026, 12, 8, 9), dialect)  # noqa: DTZ001


def test_a_clock_is_only_needed_at_the_boundary(make_api: MakeApi) -> None:
    api = make_api(Settings(slot_capacity=1))
    assert isinstance(api.clock, MutableClock)


def _race(apis: list[Api], make_call: Callable[[int, Api], str]) -> list[str]:
    barrier = threading.Barrier(len(apis))

    def attempt(index: int) -> str:
        barrier.wait()
        return make_call(index, apis[index])

    with ThreadPoolExecutor(max_workers=len(apis)) as pool:
        return list(pool.map(attempt, range(len(apis))))


def test_concurrent_bookings_for_one_patient_cannot_exceed_the_cap(
    make_api: MakeApi, tmp_path: Path
) -> None:
    db = file_url(tmp_path / "riverbend.db")
    apis = [make_api(db_url=db) for _ in range(6)]
    shortest = min(apis[0].clinic.types, key=lambda t: t.duration_minutes).id
    starts = [datetime.fromisoformat(s["start"]) for s in apis[0].slots(shortest, 6)]

    def call(index: int, api: Api) -> str:
        request = BookIn(
            type=shortest, start=starts[index], name="Alex Doe", date_of_birth="1990-01-02"
        )
        try:
            api.app.state.service.book(f"cap-racer-{index:04d}", request, dry_run=False, key=None)
        except ApiError as error:
            return error.body.code
        return "booked"

    outcomes = _race(apis, call)
    assert outcomes.count("booked") == 3  # the cap, however the writers interleave
    assert set(outcomes) == {"booked", "too_many_upcoming_appointments"}


def test_concurrent_commits_with_one_key_book_once(make_api: MakeApi, tmp_path: Path) -> None:
    db = file_url(tmp_path / "riverbend.db")
    apis = [make_api(db_url=db) for _ in range(6)]
    type_id = apis[0].clinic.types[0].id
    start = datetime.fromisoformat(apis[0].slots(type_id)[0]["start"])
    request = BookIn(type=type_id, start=start, name="Alex Doe", date_of_birth="1990-01-02")

    def call(_: int, api: Api) -> str:
        result = api.app.state.service.book(
            "same-key-session", request, dry_run=False, key="shared-commit-key"
        )
        return str(result.code)

    codes = _race(apis, call)
    assert len(set(codes)) == 1  # every writer got the first booking's result
    found = apis[0].client.post(
        "/appointment-lookup",
        json={"name": "Alex Doe", "date_of_birth": "1990-01-02"},
        headers=apis[0].headers("verify-session-1"),
    )
    assert len(found.json()["appointments"]) == 1


def _flagged(make_api: MakeApi, tmp_path: Path) -> tuple[Api, dict[str, Any], str]:
    """An appointment that no longer fits the seed (its weekday is now closed), and the new app."""
    db = file_url(tmp_path / "riverbend.db")
    first = make_api(db_url=db)
    type_id = first.clinic.types[0].id
    booked = first.book("session-one-aaaa", first.slots(type_id)[0]["start"], type_id).json()
    weekday = datetime.fromisoformat(booked["appointment"]["start"]).strftime("%A").lower()
    changed = json.loads(SEED.read_text())
    changed["officeHours"][weekday] = None
    new_seed = tmp_path / "seed.json"
    new_seed.write_text(json.dumps(changed))
    second = make_api(db_url=db, seed=new_seed)
    second.client.post(
        "/appointment-lookup",
        json={"code": booked["code"]},
        headers=second.headers("session-two-bbbb"),
    )
    return second, booked, type_id


def test_a_flagged_appointment_keeps_its_capacity_until_it_is_cancelled_or_moved(
    make_api: MakeApi, tmp_path: Path
) -> None:
    second, booked, _ = _flagged(make_api, tmp_path)
    start = datetime.fromisoformat(booked["appointment"]["start"])
    end = datetime.fromisoformat(booked["appointment"]["end"])
    with second.app.state.service.store.begin(write=False) as uow:
        holding = uow.active_between(start, end)
    assert [str(a.id) for a in holding] == [booked["appointment"]["id"]]
    url = f"/appointments/{booked['appointment']['id']}"
    second.client.delete(url, headers=second.headers("session-two-bbbb"))
    with second.app.state.service.store.begin(write=False) as uow:
        assert uow.active_between(start, end) == []  # cancelling releases it


def test_rescheduling_a_flagged_appointment_to_a_valid_slot_clears_the_flag(
    make_api: MakeApi, tmp_path: Path
) -> None:
    second, booked, type_id = _flagged(make_api, tmp_path)
    url = f"/appointments/{booked['appointment']['id']}"
    headers = second.headers("session-two-bbbb")
    assert second.client.get(url, headers=headers).json()["flag"]
    target = second.slots(type_id, 5)[0]["start"]  # open under the new seed, so on another weekday
    moved = second.client.patch(url, json={"start": target}, headers=headers)
    assert moved.status_code == 200, moved.text
    assert moved.json()["appointment"]["flag"] is None
    assert second.client.get(url, headers=headers).json()["flag"] is None
