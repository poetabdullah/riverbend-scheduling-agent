"""The verification deadline is in the clinic's zone (R-103), and the session id, a bearer secret,
is not stored whole where it is not needed (R-37, A-02)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from riverbend.domain.config import Settings
from riverbend.domain.verification import session_fingerprint
from riverbend.storage.models import HandoffRow
from tests.contract.conftest import Api


def lookup_by_code(api: Api, session: str) -> dict[str, object]:
    slot = api.slots("lab-work", limit=1)[0]
    code = api.book("booker-session-1", slot["start"], "lab-work").json()["code"]
    found = api.client.post(
        "/appointment-lookup", json={"code": code}, headers=api.headers(session)
    )
    assert found.status_code == 200
    return dict(found.json())


def test_the_verification_deadline_has_the_clinic_zones_offset_not_utc(api: Api) -> None:
    stamp = str(lookup_by_code(api, "looker-session-1")["grant_expires_at"])
    expected = (api.clock.now() + timedelta(minutes=Settings().grant_ttl_minutes)).astimezone(
        api.clinic.zone
    )
    assert not stamp.endswith("Z")
    given = datetime.fromisoformat(stamp)
    assert given == expected
    assert given.utcoffset() == expected.utcoffset()
    assert stamp.endswith(expected.strftime("%z")[:3] + ":" + expected.strftime("%z")[3:])


def test_the_deadline_follows_the_clinics_clock_changes(make_api: Callable[..., Api]) -> None:
    api = make_api()
    api.clock.advance(days=100)  # past the March change to daylight time
    stamp = str(lookup_by_code(api, "looker-session-2")["grant_expires_at"])
    assert datetime.fromisoformat(stamp).utcoffset() == (
        (api.clock.now() + timedelta(minutes=15)).astimezone(api.clinic.zone).utcoffset()
    )


def test_a_handoff_keeps_a_fingerprint_of_the_session_never_the_id(api: Api) -> None:
    session = "handoff-session-bearer-9999"
    assert api.client.post("/handoff", json={}, headers=api.headers(session)).status_code == 200
    with Session(api.app.state.engine) as db:
        row = db.scalars(select(HandoffRow)).one()
    assert row.session_id == session_fingerprint(session)
    assert session not in row.session_id
