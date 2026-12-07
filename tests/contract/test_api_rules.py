"""Edge cases and guarantees through the API: idempotency, re-check at commit, privacy, the
started-appointment rule, boundary times, removed types (R-15, R-16, R-97, R-112, R-118, R-120)."""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import pytest

from tests.contract.conftest import Api
from tests.contract.test_api_behaviour import S1, S2, S3, booked, error

MakeApi = Callable[..., Api]


def keys_and_strings(value: Any) -> tuple[set[str], list[str]]:
    keys: set[str] = set()
    strings: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            keys.add(key)
            more_keys, more_strings = keys_and_strings(item)
            keys |= more_keys
            strings += more_strings
    elif isinstance(value, list):
        for item in value:
            more_keys, more_strings = keys_and_strings(item)
            keys |= more_keys
            strings += more_strings
    elif isinstance(value, str):
        strings.append(value)
    return keys, strings


# ----- idempotency and the commit-time re-check (R-97) --------------------------


def test_a_key_reused_for_a_different_request_is_refused(api: Api) -> None:
    type_id = api.clinic.types[0].id
    first, second = api.slots(type_id)[:2]
    headers = api.headers(S1, "commit-key-0001")
    body = {
        "type": type_id,
        "start": first["start"],
        "name": "Alex Doe",
        "date_of_birth": "1990-01-02",
    }
    assert api.client.post("/appointments", json=body, headers=headers).status_code == 200
    other = {**body, "start": second["start"]}
    reused = api.client.post("/appointments", json=other, headers=headers)
    error(reused, 409, "idempotency_key_reused")
    booked_one = booked(api, "session-other-zzzz", 3, name="Pat Two", dob="1980-01-01")
    url = f"/appointments/{booked_one['appointment']['id']}"
    api.client.post(
        "/appointment-lookup", json={"code": booked_one["code"]}, headers=api.headers(S1)
    )
    cross = api.client.delete(url, headers=headers)  # same key, a different operation
    error(cross, 409, "idempotency_key_reused")


@pytest.mark.parametrize("operation", ["cancel", "confirm", "reschedule"])
def test_replaying_a_commit_with_its_key_returns_the_first_result_once(
    api: Api, operation: str
) -> None:
    first = booked(api)
    url = f"/appointments/{first['appointment']['id']}"
    target = api.slots(api.clinic.types[0].id, 10)[6]["start"]
    headers = api.headers(S1, "commit-key-0002")
    calls = {
        "cancel": lambda: api.client.delete(url, headers=headers),
        "confirm": lambda: api.client.post(f"{url}/confirm", headers=headers),
        "reschedule": lambda: api.client.patch(url, json={"start": target}, headers=headers),
    }
    one, two = calls[operation](), calls[operation]()
    assert one.status_code == two.status_code == 200
    assert one.json() == two.json()  # without the key the second cancel or confirm would be a 409


def test_a_replayed_booking_returns_the_original_full_code(api: Api) -> None:
    type_id = api.clinic.types[0].id
    body = {
        "type": type_id,
        "start": api.slots(type_id)[0]["start"],
        "name": "Alex Doe",
        "date_of_birth": "1990-01-02",
    }
    headers = api.headers(S1, "commit-key-0003")
    one = api.client.post("/appointments", json=body, headers=headers).json()
    two = api.client.post("/appointments", json=body, headers=headers).json()
    assert one["code"] == two["code"]
    assert len(one["code"]) == 8


def test_commit_rechecks_after_another_session_takes_the_prepared_slot(api: Api) -> None:
    type_id = api.clinic.types[0].id
    start = api.slots(type_id)[0]["start"]
    assert api.book(S1, start, type_id, dry_run=True).status_code == 200  # prepared, not held
    assert api.book(S2, start, type_id, name="Sam Roe", dob="1980-05-05").status_code == 200
    error(api.book(S1, start, type_id), 409, "slot_unavailable")


def test_reschedule_commit_rechecks_after_the_prepared_slot_is_taken(api: Api) -> None:
    mine = booked(api, S1, 0)
    target = api.slots(api.clinic.types[0].id, 10)[5]["start"]
    url = f"/appointments/{mine['appointment']['id']}"
    prepared = api.client.patch(
        url, json={"start": target}, headers=api.headers(S1), params={"dry_run": True}
    )
    assert prepared.status_code == 200
    assert (
        api.book(S2, target, api.clinic.types[0].id, name="Sam Roe", dob="1980-05-05").status_code
        == 200
    )
    error(
        api.client.patch(url, json={"start": target}, headers=api.headers(S1)),
        409,
        "slot_unavailable",
    )
    assert (
        api.client.get(url, headers=api.headers(S1)).json()["start"] == mine["appointment"]["start"]
    )


# ----- privacy of every response (R-120) ----------------------------------------


def test_no_response_contains_a_date_of_birth_and_the_full_code_appears_only_at_booking(
    api: Api,
) -> None:
    type_id = api.clinic.types[0].id
    slots = api.slots(type_id, 10)
    prepared = api.book(S1, slots[0]["start"], type_id, dry_run=True)
    done = api.book(S1, slots[0]["start"], type_id)
    appointment_id = done.json()["appointment"]["id"]
    url = f"/appointments/{appointment_id}"
    responses = {
        "prepare": prepared,
        "book": done,
        "lookup": api.client.post(
            "/appointment-lookup",
            json={"name": "Alex Doe", "date_of_birth": "1990-01-02"},
            headers=api.headers(S2),
        ),
        "get": api.client.get(url, headers=api.headers(S2)),
        "reschedule": api.client.patch(
            url, json={"start": slots[4]["start"]}, headers=api.headers(S2)
        ),
        "confirm": api.client.post(f"{url}/confirm", headers=api.headers(S2)),
        "cancel": api.client.delete(url, headers=api.headers(S2)),
    }
    for name, response in responses.items():
        assert response.status_code == 200, (name, response.text)
        keys, strings = keys_and_strings(response.json())
        assert "date_of_birth" not in keys, name
        assert "1990-01-02" not in strings, name
    assert responses["prepare"].json()["code"] is None
    assert len(responses["book"].json()["code"]) == 8
    for name in ("reschedule", "confirm", "cancel"):
        assert responses[name].json()["code"] is None
        assert len(responses[name].json()["appointment"]["code_hint"]) == 4
    assert all(len(a["code_hint"]) == 4 for a in responses["lookup"].json()["appointments"])
    assert len(responses["get"].json()["code_hint"]) == 4


# ----- appointments that have started (R-118) -----------------------------------


@pytest.mark.parametrize("operation", ["cancel", "confirm", "reschedule"])
@pytest.mark.parametrize("minutes_before", [0, 1])
def test_started_appointments_cannot_be_changed_but_a_minute_earlier_can(
    api: Api, operation: str, minutes_before: int
) -> None:
    first = booked(api)
    url = f"/appointments/{first['appointment']['id']}"
    target = api.slots(api.clinic.types[0].id, 10)[6]["start"]
    api.clock.instant = datetime.fromisoformat(first["appointment"]["start"]) - timedelta(
        minutes=minutes_before
    )
    api.client.post("/appointment-lookup", json={"code": first["code"]}, headers=api.headers(S1))
    calls = {
        "cancel": lambda: api.client.delete(url, headers=api.headers(S1)),
        "confirm": lambda: api.client.post(f"{url}/confirm", headers=api.headers(S1)),
        "reschedule": lambda: api.client.patch(
            url, json={"start": target}, headers=api.headers(S1)
        ),
    }
    response = calls[operation]()
    if minutes_before == 0:  # now == start counts as started
        error(response, 409, "appointment_in_past")
    else:
        assert response.status_code == 200


# ----- boundary times through the API (R-15, R-16, R-103) ---------------------------


def test_the_notice_edge_the_closing_edge_and_the_window_edge_are_accepted_exactly(
    make_api: MakeApi,
) -> None:
    api = make_api()
    clinic, type_id = api.clinic, api.clinic.types[0].id
    minutes = clinic.types[0].duration_minutes
    monday = api.clock.now().astimezone(clinic.zone)
    notice = (monday + timedelta(minutes=60)).isoformat()  # exactly the minimum notice
    assert api.book(S1, notice, type_id, name="Pat One").status_code == 200
    tuesday = (monday + timedelta(days=1)).date()
    closing = clinic.hours_on(tuesday)
    assert closing is not None
    close_dt = datetime.combine(tuesday, closing.close, tzinfo=clinic.zone)
    last = close_dt - timedelta(minutes=minutes)
    assert (
        api.book(S2, last.isoformat(), type_id, name="Pat Two", dob="1985-01-01").status_code == 200
    )
    error(
        api.book(
            S3,
            (last + timedelta(minutes=15)).isoformat(),
            type_id,
            name="Pat Three",
            dob="1975-01-01",
        ),
        422,
        "outside_office_hours",
    )


def test_the_booking_window_edge(make_api: MakeApi) -> None:
    api = make_api()
    api.clock.instant = datetime.fromisoformat("2026-12-07T16:00:00+00:00")  # 09:00 local, a Monday
    edge = api.clock.now() + timedelta(days=60)  # a Friday at 09:00 local
    local_edge = edge.astimezone(api.clinic.zone)
    assert api.book(S1, local_edge.isoformat(), api.clinic.types[0].id).status_code == 200
    beyond = (local_edge + timedelta(minutes=15)).isoformat()
    error(
        api.book(S2, beyond, api.clinic.types[0].id, name="Pat Two", dob="1985-01-01"),
        422,
        "beyond_booking_window",
    )


def test_bookings_either_side_of_the_dst_change_use_the_right_offset(make_api: MakeApi) -> None:
    api = make_api()
    clinic, type_id = api.clinic, api.clinic.types[0].id
    api.clock.instant = datetime.fromisoformat("2027-03-08T14:00:00+00:00")
    before_day, after_day = datetime(2027, 3, 12), datetime(2027, 3, 15)  # noqa: DTZ001 - dates only
    results = []
    for index, day in enumerate((before_day, after_day)):
        hours = clinic.hours_on(day.date())
        assert hours is not None
        start = datetime.combine(day.date(), hours.open, tzinfo=clinic.zone)
        response = api.book(
            f"dst-session-{index:04d}",
            start.isoformat(),
            type_id,
            name=f"Pat {index}",
            dob="1985-01-01",
        )
        assert response.status_code == 200, response.text
        results.append(response.json()["appointment"])
    assert results[0]["start"].endswith("-07:00")  # before the change
    assert results[1]["start"].endswith("-06:00")  # after it, same wall-clock opening
    assert results[0]["description"].endswith("MST")
    assert results[1]["description"].endswith("MDT")


# ----- reference flows that must not break (R-112) ------------------------------


def test_a_removed_type_does_not_break_lookup_get_or_cancel(
    make_api: MakeApi, tmp_path: Any
) -> None:
    import json

    from riverbend.storage.engine import file_url
    from tests.contract.conftest import SEED

    db = file_url(tmp_path / "riverbend.db")
    first = make_api(db_url=db)
    type_id = first.clinic.types[1].id
    made = first.book(S1, first.slots(type_id)[0]["start"], type_id).json()
    changed = json.loads(SEED.read_text())
    changed["appointmentTypes"] = [t for t in changed["appointmentTypes"] if t["id"] != type_id]
    new_seed = tmp_path / "seed.json"
    new_seed.write_text(json.dumps(changed))
    second = make_api(db_url=db, seed=new_seed)
    found = second.client.post(
        "/appointment-lookup", json={"code": made["code"]}, headers=second.headers(S2)
    )
    assert found.status_code == 200
    view = found.json()["appointments"][0]
    assert view["type_name"] == type_id
    assert view["flag"] == "appointment type no longer offered"
    url = f"/appointments/{made['appointment']['id']}"
    assert second.client.get(url, headers=second.headers(S2)).status_code == 200
    confirmed = second.client.post(f"{url}/confirm", headers=second.headers(S2)).json()
    assert (
        confirmed["appointment"]["flag"] == "appointment type no longer offered"
    )  # confirm keeps it
    refused = second.client.patch(
        url, json={"start": "2026-12-15T10:00:00-07:00"}, headers=second.headers(S2)
    )
    error(refused, 422, "invalid_request")  # the type is gone, so it cannot be moved
    cancelled = second.client.delete(url, headers=second.headers(S2)).json()
    assert cancelled["appointment"]["status"] == "cancelled"
    assert cancelled["appointment"]["flag"] is None
