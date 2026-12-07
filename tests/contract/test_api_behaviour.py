"""Route behaviour through the in-process ASGI transport (R-13 to R-16, R-18, R-21, R-32 to R-41,
R-61, R-91 to R-97, R-107, R-108 and the anti-hoarding limits in A-15)."""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from riverbend.domain.config import ClinicConfig, Settings
from tests.contract.conftest import Api

MakeApi = Callable[..., Api]
S1, S2, S3 = "session-one-aaaa", "session-two-bbbb", "session-three-cc"


def type_ids(clinic: ClinicConfig) -> tuple[str, str]:
    return clinic.types[0].id, clinic.types[1].id


def booked(api: Api, session: str = S1, index: int = 0, **kwargs: Any) -> dict[str, Any]:
    type_id = kwargs.pop("type_id", api.clinic.types[0].id)
    start = api.slots(type_id, 20)[index]["start"]
    response = api.book(session, start, type_id, **kwargs)
    assert response.status_code == 200, response.text
    return dict(response.json())


def error(response: Any, status: int, code: str) -> dict[str, str]:
    assert response.status_code == status, response.text
    body = dict(response.json())
    assert set(body) == {"code", "message", "next_step"}
    assert body["code"] == code
    return body


# ----- reference data ---------------------------------------------------------


def test_types_and_clinic_info_come_from_the_seed(api: Api) -> None:
    types = api.client.get("/appointment-types").json()
    assert [(t["id"], t["name"], t["duration_minutes"]) for t in types] == [
        (t.id, t.name, t.duration_minutes) for t in api.clinic.types
    ]
    info = api.client.get("/clinic-info").json()
    assert info["phone"] == api.clinic.phone
    assert info["address"] == api.clinic.address
    assert info["faq"][0]["question"] == api.clinic.faq[0].question
    assert len(info["hours"]) == 7


def test_insurance_answers_exact_near_and_unlisted(api: Api) -> None:
    plan = api.clinic.accepted_plans[0]
    exact = api.client.get("/insurance", params={"plan": plan.upper()}).json()
    assert (exact["result"], exact["candidates"]) == ("accepted", [plan])
    near = api.client.get("/insurance", params={"plan": "Blue Cross"}).json()
    assert near["result"] == "clarify"
    other = api.client.get("/insurance", params={"plan": "Zzyzx Health"}).json()
    assert (other["result"], other["candidates"]) == ("not_listed", [])
    assert other["notes"] == api.clinic.insurance_notes


def test_handoff_gives_a_reference_phone_and_hours(api: Api) -> None:
    response = api.client.post(
        "/handoff", json={"reason": "wants a human"}, headers=api.headers(S1)
    )
    body = response.json()
    assert body["reference"].startswith("HO-")
    assert body["phone"] == api.clinic.phone
    assert len(body["hours"]) == 7
    again = api.client.post("/handoff", json={}, headers=api.headers(S1)).json()
    assert again["reference"] != body["reference"]


# ----- availability -----------------------------------------------------------


def test_availability_is_limited_filtered_and_says_when_there_is_more(api: Api) -> None:
    type_id = api.clinic.types[0].id
    day = api.clock.now().astimezone(api.clinic.zone).date()
    params = {"type": type_id, "from": str(day), "to": str(day + timedelta(days=14))}
    body = api.client.get("/availability", params={**params, "limit": 3}).json()
    assert len(body["slots"]) == 3
    assert body["has_more"] is True
    assert all(s["description"] for s in body["slots"])
    afternoon = api.slots(type_id, 20, part_of_day="afternoon")
    assert afternoon
    assert all(datetime.fromisoformat(s["start"]).hour >= 12 for s in afternoon)
    tuesdays = api.slots(type_id, 20, weekdays="tuesday", after="15:00", before="16:00")
    assert tuesdays
    assert all(datetime.fromisoformat(s["start"]).strftime("%A") == "Tuesday" for s in tuesdays)
    assert api.slots(type_id, 5, weekdays="sunday") == []


def test_spread_offers_different_days_and_times_but_the_default_is_the_earliest(api: Api) -> None:
    type_id = api.clinic.types[0].id
    earliest = api.slots(type_id, 5, part_of_day="afternoon")
    spread = api.slots(type_id, 5, part_of_day="afternoon", spread="true")
    days = {s["start"][:10] for s in spread}
    assert len(days) == 5
    assert all(int(s["start"][11:13]) >= 13 for s in spread)
    assert len({s["start"][:10] for s in earliest}) < 5  # the default is the first five in a row


@pytest.mark.parametrize(
    "params",
    [
        {"type": "no-such-type", "from": "2026-12-08", "to": "2026-12-09"},
        {"from": "2026-12-09", "to": "2026-12-08"},
        {"from": "2026-12-08", "to": "2028-12-08"},
        {"from": "2026-12-08", "to": "2026-12-09", "limit": 21},
        {"from": "2026-12-08", "to": "2026-12-09", "after": "25:99"},
        {"from": "not-a-date", "to": "2026-12-09"},
    ],
)
def test_bad_availability_requests_get_the_error_shape(api: Api, params: dict[str, Any]) -> None:
    query = {"type": api.clinic.types[0].id, **params}
    error(api.client.get("/availability", params=query), 422, "invalid_request")


# ----- booking ----------------------------------------------------------------


def test_prepare_changes_nothing_and_commit_returns_a_code(api: Api) -> None:
    type_id = api.clinic.types[0].id
    start = api.slots(type_id)[0]["start"]
    prepared = api.book(S1, start, type_id, dry_run=True).json()
    assert prepared["dry_run"] is True
    assert prepared["code"] is None
    assert api.slots(type_id)[0]["start"] == start  # still open: prepare does not hold the slot
    done = api.book(S1, start, type_id).json()
    assert len(done["code"]) == 8
    assert done["appointment"]["status"] == "booked"
    assert done["appointment"]["code_hint"] == done["code"][-4:]
    assert api.slots(type_id)[0]["start"] != start


def test_booking_the_same_slot_is_refused_with_next_step(api: Api) -> None:
    type_id = api.clinic.types[0].id
    first = booked(api)
    refused = api.book(S2, first["appointment"]["start"], type_id, name="Sam Roe", dob="1980-05-05")
    assert "availability" in error(refused, 409, "slot_unavailable")["next_step"]


def test_a_slot_overlapping_a_longer_appointment_of_another_type_is_refused(
    api: Api, clinic: ClinicConfig
) -> None:
    longest = max(clinic.types, key=lambda t: t.duration_minutes).id
    shortest = min(clinic.types, key=lambda t: t.duration_minutes).id
    first = booked(api, type_id=longest)
    inside = datetime.fromisoformat(first["appointment"]["start"]) + timedelta(minutes=15)
    refused = api.book(S2, inside.isoformat(), shortest, name="Sam Roe", dob="1980-05-05")
    error(refused, 409, "slot_unavailable")


@pytest.mark.parametrize("capacity", [1, 2])
def test_capacity_setting_controls_how_many_can_share_a_slot(
    make_api: MakeApi, capacity: int
) -> None:
    api = make_api(Settings(slot_capacity=capacity))
    type_id = api.clinic.types[0].id
    start = api.slots(type_id)[0]["start"]
    assert api.book(S1, start, type_id, name="Pat One").status_code == 200
    second = api.book(S2, start, type_id, name="Pat Two", dob="1985-01-01")
    assert second.status_code == (200 if capacity == 2 else 409)
    if capacity == 2:
        error(
            api.book(S3, start, type_id, name="Pat Three", dob="1975-01-01"),
            409,
            "slot_unavailable",
        )


def test_patient_overlap_and_full_slot_give_identical_errors(make_api: MakeApi) -> None:
    api = make_api(Settings(slot_capacity=2))
    type_id = api.clinic.types[0].id
    start = api.slots(type_id)[0]["start"]
    api.book(S1, start, type_id, name="Pat One")
    own = api.book(S2, start, type_id, name="PAT  one")  # same patient, overlapping
    api.book(S3, start, type_id, name="Pat Two", dob="1985-01-01")
    full = api.book("session-four-dddd", start, type_id, name="Pat Three", dob="1975-01-01")
    assert own.status_code == full.status_code == 409
    assert own.json() == full.json()


@pytest.mark.parametrize(
    ("start", "code"),
    [
        ("2026-12-07T07:45:00-07:00", "insufficient_notice"),
        ("2026-12-06T10:00:00-07:00", "slot_in_past"),
        ("2027-06-01T10:00:00-06:00", "beyond_booking_window"),
        ("2026-12-25T10:00:00-07:00", "closed_date"),
        ("2026-12-13T10:00:00-07:00", "outside_office_hours"),
        ("2026-12-08T09:07:00-07:00", "off_grid"),
        ("2026-12-08T09:00:30-07:00", "off_grid"),
        ("2026-12-08T03:00:00-07:00", "outside_office_hours"),
    ],
)
def test_slot_rule_violations_are_422_with_stable_codes(api: Api, start: str, code: str) -> None:
    error(api.book(S1, start, api.clinic.types[0].id), 422, code)


def test_naive_start_unknown_type_and_bad_dob_are_invalid_requests(api: Api) -> None:
    type_id = api.clinic.types[0].id
    start = api.slots(type_id)[0]["start"]
    error(api.book(S1, "2026-12-08T09:00:00", type_id), 422, "invalid_request")
    error(api.book(S1, start, "no-such-type"), 422, "invalid_request")
    error(api.book(S1, start, type_id, dob="2999-01-01"), 422, "invalid_request")
    error(api.book(S1, start, type_id, dob="1800-01-01"), 422, "invalid_request")
    error(api.book(S1, start, type_id, name="   "), 422, "invalid_request")
    missing_header = api.client.post("/appointments", json={})
    error(missing_header, 422, "invalid_request")


# ----- verification -----------------------------------------------------------


def test_lookup_by_code_and_by_identity_unlock_the_right_appointments(api: Api) -> None:
    first = booked(api, S1, 0)
    second = booked(api, S1, 5)
    other = booked(api, S2, 9, name="Sam Roe", dob="1980-05-05")
    by_code = api.client.post(
        "/appointment-lookup", json={"code": first["code"].lower()}, headers=api.headers(S3)
    )
    assert [a["id"] for a in by_code.json()["appointments"]] == [first["appointment"]["id"]]
    # the code unlocked only its own appointment, not the same patient's other one
    error(
        api.client.get(f"/appointments/{second['appointment']['id']}", headers=api.headers(S3)),
        404,
        "not_found",
    )
    by_name = api.client.post(
        "/appointment-lookup",
        json={"name": " alex DOE", "date_of_birth": "1990-01-02"},
        headers=api.headers("session-five-eeee"),
    )
    ids = {a["id"] for a in by_name.json()["appointments"]}
    assert ids == {first["appointment"]["id"], second["appointment"]["id"]}
    assert other["appointment"]["id"] not in ids


def test_not_found_wrong_details_and_missing_grant_are_byte_identical(api: Api) -> None:
    first = booked(api)
    unknown_code = api.client.post(
        "/appointment-lookup", json={"code": "ZZZZ2345"}, headers=api.headers(S2)
    )
    wrong_dob = api.client.post(
        "/appointment-lookup",
        json={"name": "Alex Doe", "date_of_birth": "1990-01-03"},
        headers=api.headers(S2),
    )
    unknown_name = api.client.post(
        "/appointment-lookup",
        json={"name": "Nobody Here", "date_of_birth": "1990-01-02"},
        headers=api.headers(S2),
    )
    no_grant = api.client.get(
        f"/appointments/{first['appointment']['id']}", headers=api.headers(S3)
    )
    random_id = api.client.get(
        "/appointments/6f1c9d0e-0000-4000-8000-000000000000", headers=api.headers(S3)
    )
    bodies = {r.text for r in (unknown_code, wrong_dob, unknown_name, no_grant, random_id)}
    assert len(bodies) == 1
    assert {
        r.status_code for r in (unknown_code, wrong_dob, unknown_name, no_grant, random_id)
    } == {404}


def test_three_failures_block_that_session_only_and_never_lock_the_record(api: Api) -> None:
    first = booked(api)
    for _ in range(3):
        error(
            api.client.post(
                "/appointment-lookup", json={"code": "NOPE2345"}, headers=api.headers(S2)
            ),
            404,
            "not_found",
        )
    blocked = api.client.post(
        "/appointment-lookup", json={"code": first["code"]}, headers=api.headers(S2)
    )
    assert "staff" in error(blocked, 429, "session_blocked")["next_step"]
    good = api.client.post(
        "/appointment-lookup", json={"code": first["code"]}, headers=api.headers(S3)
    )
    assert good.status_code == 200  # the record is not locked; another session still verifies


def test_a_lookup_failure_does_not_reset_after_a_success(api: Api) -> None:
    first = booked(api)
    bad = {"code": "NOPE2345"}
    api.client.post("/appointment-lookup", json=bad, headers=api.headers(S2))
    api.client.post("/appointment-lookup", json=bad, headers=api.headers(S2))
    ok = api.client.post(
        "/appointment-lookup", json={"code": first["code"]}, headers=api.headers(S2)
    )
    assert ok.status_code == 200
    api.client.post("/appointment-lookup", json=bad, headers=api.headers(S2))  # third failure
    after = api.client.post(
        "/appointment-lookup", json={"code": first["code"]}, headers=api.headers(S2)
    )
    error(after, 429, "session_blocked")


def test_global_failures_slow_verification_but_real_verifiers_are_exempt(
    make_api: MakeApi,
) -> None:
    api = make_api(Settings(global_failures_per_minute=3))
    first = booked(api, S1)
    code = {"code": first["code"]}
    bad = {"code": "NOPE2345"}
    delays: list[float] = []
    for index in range(8):
        api.sleeps.clear()
        response = api.client.post(
            "/appointment-lookup", json=bad, headers=api.headers(f"attacker-{index:04d}-x")
        )
        assert response.status_code == 404  # slowed, never refused
        delays.append(api.sleeps[-1])
    assert delays == sorted(delays)
    assert delays[0] == 0.0
    assert delays[3] == 0.0  # at the limit of 3, not over it
    assert delays[-1] > delays[4] > 0  # then grows with each failure

    for _ in range(2):  # S1 made this booking, so looking it up proves nothing: still slowed
        api.sleeps.clear()
        own = api.client.post("/appointment-lookup", json=code, headers=api.headers(S1))
        assert own.status_code == 200
        assert api.sleeps[-1] > 0

    api.sleeps.clear()  # S2 did not make it: its first lookup is slowed like anyone's ...
    assert (
        api.client.post("/appointment-lookup", json=code, headers=api.headers(S2)).status_code
        == 200
    )
    assert api.sleeps[-1] > 0
    api.sleeps.clear()  # ... and having verified someone else's appointment earns the exemption
    assert (
        api.client.post("/appointment-lookup", json=code, headers=api.headers(S2)).status_code
        == 200
    )
    assert api.sleeps == [0.0]


def test_lookup_request_needs_exactly_one_method(api: Api) -> None:
    for body in (
        {},
        {"code": "ABCD2345", "name": "A B", "date_of_birth": "1990-01-02"},
        {"name": "A B"},
    ):
        error(
            api.client.post("/appointment-lookup", json=body, headers=api.headers(S1)),
            422,
            "invalid_request",
        )


def test_grants_expire(api: Api) -> None:
    first = booked(api)
    url = f"/appointments/{first['appointment']['id']}"
    assert api.client.get(url, headers=api.headers(S1)).status_code == 200
    api.clock.advance(minutes=16)
    error(api.client.get(url, headers=api.headers(S1)), 404, "not_found")


# ----- reschedule, cancel, confirm ---------------------------------------------


def test_reschedule_keeps_code_and_type_resets_confirmation(api: Api) -> None:
    first = booked(api)
    appointment_id = first["appointment"]["id"]
    url = f"/appointments/{appointment_id}"
    api.client.post(f"{url}/confirm", headers=api.headers(S1))
    target = api.slots(api.clinic.types[0].id, 10)[4]["start"]
    prepared = api.client.patch(
        url, json={"start": target}, headers=api.headers(S1), params={"dry_run": True}
    )
    assert prepared.json()["dry_run"] is True
    assert (
        api.client.get(url, headers=api.headers(S1)).json()["start"]
        == first["appointment"]["start"]
    )
    moved = api.client.patch(url, json={"start": target}, headers=api.headers(S1)).json()
    assert moved["appointment"]["start"] == target
    assert moved["appointment"]["status"] == "booked"  # a confirmation was for the old time
    by_code = api.client.post(
        "/appointment-lookup", json={"code": first["code"]}, headers=api.headers(S2)
    )
    assert by_code.json()["appointments"][0]["id"] == appointment_id  # same code after the move
    assert (
        api.slots(api.clinic.types[0].id, 20)[0]["start"] == first["appointment"]["start"]
    )  # old slot freed


def test_reschedule_cannot_change_type_and_cannot_pick_the_same_time(
    api: Api, clinic: ClinicConfig
) -> None:
    first = booked(api)
    url = f"/appointments/{first['appointment']['id']}"
    other_type = clinic.types[1].id
    target = api.slots(other_type, 10)[3]["start"]
    changed = api.client.patch(
        url, json={"start": target, "type": other_type}, headers=api.headers(S1)
    )
    assert "cancellation" in error(changed, 409, "type_change_not_allowed")["next_step"]
    same = api.client.patch(
        url, json={"start": first["appointment"]["start"]}, headers=api.headers(S1)
    )
    error(same, 409, "same_time")


@pytest.mark.parametrize("capacity", [1, 2])
def test_reschedule_may_overlap_its_own_original_slot(make_api: MakeApi, capacity: int) -> None:
    api = make_api(Settings(slot_capacity=capacity))
    first = booked(api)
    start = datetime.fromisoformat(first["appointment"]["start"])
    shifted = (start + timedelta(minutes=15)).isoformat()
    url = f"/appointments/{first['appointment']['id']}"
    moved = api.client.patch(url, json={"start": shifted}, headers=api.headers(S1))
    assert moved.status_code == 200, moved.text


def test_reschedule_into_a_taken_slot_keeps_the_original(api: Api) -> None:
    mine = booked(api, S1, 0)
    theirs = booked(api, S2, 5, name="Sam Roe", dob="1980-05-05")
    url = f"/appointments/{mine['appointment']['id']}"
    refused = api.client.patch(
        url, json={"start": theirs["appointment"]["start"]}, headers=api.headers(S1)
    )
    error(refused, 409, "slot_unavailable")
    assert (
        api.client.get(url, headers=api.headers(S1)).json()["start"] == mine["appointment"]["start"]
    )


def test_cancel_frees_the_slot_keeps_the_record_and_blocks_further_changes(api: Api) -> None:
    first = booked(api)
    url = f"/appointments/{first['appointment']['id']}"
    prepared = api.client.delete(url, headers=api.headers(S1), params={"dry_run": True}).json()
    assert prepared["appointment"]["status"] == "cancelled"  # what the state would become
    assert api.client.get(url, headers=api.headers(S1)).json()["status"] == "booked"  # unchanged
    cancelled = api.client.delete(url, headers=api.headers(S1)).json()
    assert cancelled["appointment"]["status"] == "cancelled"
    assert api.slots(api.clinic.types[0].id)[0]["start"] == first["appointment"]["start"]
    assert (
        api.client.get(url, headers=api.headers(S1)).json()["status"] == "cancelled"
    )  # kept for audit
    error(api.client.delete(url, headers=api.headers(S1)), 409, "invalid_transition")
    error(api.client.post(f"{url}/confirm", headers=api.headers(S1)), 409, "invalid_transition")
    target = api.slots(api.clinic.types[0].id)[2]["start"]
    error(
        api.client.patch(url, json={"start": target}, headers=api.headers(S1)),
        409,
        "invalid_transition",
    )
    gone = api.client.post(
        "/appointment-lookup", json={"code": first["code"]}, headers=api.headers(S2)
    )
    error(gone, 404, "not_found")  # a cancelled appointment cannot be reached by its code


def test_confirm_once_and_not_after_the_appointment_has_started(api: Api) -> None:
    first = booked(api)
    url = f"/appointments/{first['appointment']['id']}"
    assert (
        api.client.post(f"{url}/confirm", headers=api.headers(S1)).json()["appointment"]["status"]
        == "confirmed"
    )
    error(api.client.post(f"{url}/confirm", headers=api.headers(S1)), 409, "invalid_transition")
    api.clock.advance(days=2)
    api.client.post("/appointment-lookup", json={"code": first["code"]}, headers=api.headers(S1))
    error(api.client.delete(url, headers=api.headers(S1)), 409, "appointment_in_past")


# ----- anti-hoarding and idempotency --------------------------------------------


def test_the_fourth_upcoming_appointment_is_refused_with_a_plain_explanation(api: Api) -> None:
    for index in range(3):
        booked(api, f"patient-session-{index:04d}", index * 6)
    type_id = api.clinic.types[0].id
    start = api.slots(type_id, 20)[-1]["start"]
    refused = api.book("another-session-1", start, type_id)
    body = error(refused, 409, "too_many_upcoming_appointments")
    assert "cancel or reschedule" in body["next_step"]
    assert "staff" in body["next_step"]
    other = api.book("another-session-2", start, type_id, name="Someone Else", dob="1970-01-01")
    assert other.status_code == 200  # the cap is per patient, not global


def test_a_session_may_make_two_bookings_not_three(api: Api) -> None:
    booked(api, S1, 0, name="Pat One")
    booked(api, S1, 5, name="Pat Two", dob="1985-01-01")
    start = api.slots(api.clinic.types[0].id, 20)[-1]["start"]
    refused = api.book(S1, start, api.clinic.types[0].id, name="Pat Three", dob="1975-01-01")
    error(refused, 429, "session_booking_limit")


def test_a_repeated_idempotency_key_replays_the_first_result(api: Api) -> None:
    type_id = api.clinic.types[0].id
    start = api.slots(type_id)[0]["start"]
    body = {"type": type_id, "start": start, "name": "Alex Doe", "date_of_birth": "1990-01-02"}
    headers = api.headers(S1, "commit-key-0001")
    first = api.client.post("/appointments", json=body, headers=headers)
    second = api.client.post("/appointments", json=body, headers=headers)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    lookup = api.client.post(
        "/appointment-lookup",
        json={"name": "Alex Doe", "date_of_birth": "1990-01-02"},
        headers=api.headers(S2),
    )
    assert len(lookup.json()["appointments"]) == 1


def test_unknown_routes_and_methods_use_the_error_shape(api: Api) -> None:
    error(api.client.get("/nope"), 404, "not_found")
    assert api.client.put("/health").status_code == 405


def test_an_unexpected_failure_still_answers_in_the_error_shape(
    api: Api, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def boom() -> None:
        raise RuntimeError("something nobody planned for")

    monkeypatch.setattr(api.app.state.service, "types", boom)
    quiet = TestClient(api.app, raise_server_exceptions=False)
    response = quiet.get("/appointment-types")
    body = error(response, 500, "internal_error")
    assert "staff" in body["next_step"]
    assert "something nobody planned for" not in response.text  # the cause is logged, not shown
    assert "something nobody planned for" in caplog.text


def test_a_date_range_at_the_end_of_time_is_an_invalid_request_not_a_crash(api: Api) -> None:
    response = api.client.get(
        "/availability",
        params={"type": api.clinic.types[0].id, "from": "9999-12-25", "to": "9999-12-31"},
    )
    error(response, 422, "invalid_request")
