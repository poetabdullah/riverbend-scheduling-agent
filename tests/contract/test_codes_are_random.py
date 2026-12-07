"""In production the API draws confirmation codes and handoff references from the CSPRNG
(R-41, R-154). The offline replays inject recorded values; nothing else may."""

from __future__ import annotations

import re

from riverbend.domain.verification import (
    CODE_ALPHABET,
    CODE_LENGTH,
    new_confirmation_code,
    new_handoff_reference,
)
from tests.contract.conftest import Api

PATIENTS = [
    ("Ana Cruz", "1980-01-01"),
    ("Ben Ode", "1981-02-02"),
    ("Cy Dane", "1982-03-03"),
    ("Di Evans", "1983-04-04"),
]


def test_an_app_built_the_normal_way_uses_the_real_generators(api: Api) -> None:
    service = api.app.state.service
    assert service.code_source is new_confirmation_code
    assert service.reference_source is new_handoff_reference


def test_booked_codes_are_distinct_and_use_the_unambiguous_alphabet(api: Api) -> None:
    slots = api.slots("lab-work", limit=len(PATIENTS))
    codes = []
    for number, ((name, dob), slot) in enumerate(zip(PATIENTS, slots, strict=True), start=1):
        booked = api.book(f"booking-session-{number}", slot["start"], "lab-work", name, dob)
        assert booked.status_code == 200, booked.text
        codes.append(booked.json()["code"])
    assert len(set(codes)) == len(PATIENTS)
    for code in codes:
        assert len(code) == CODE_LENGTH
        assert set(code) <= set(CODE_ALPHABET)


def test_handoff_references_are_distinct_and_well_formed(api: Api) -> None:
    references = [
        api.client.post("/handoff", json={}, headers=api.headers(f"handoff-session-{n}")).json()[
            "reference"
        ]
        for n in range(1, 5)
    ]
    assert len(set(references)) == len(references)
    assert all(re.fullmatch(rf"HO-[{CODE_ALPHABET}]{{6}}", ref) for ref in references)


def test_a_prepare_shows_no_code_and_does_not_use_one_up(api: Api) -> None:
    slot = api.slots("lab-work", limit=1)[0]
    prepared = api.book("prepare-session-1", slot["start"], "lab-work", dry_run="true")
    assert prepared.status_code == 200
    assert prepared.json()["code"] is None
    real = api.book("prepare-session-1", slot["start"], "lab-work")
    assert real.status_code == 200
    assert len(real.json()["code"]) == CODE_LENGTH
