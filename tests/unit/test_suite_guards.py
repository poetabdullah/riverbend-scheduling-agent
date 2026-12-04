import json
import os
import socket
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pytest_socket import SocketBlockedError

from riverbend.clock import FixedClock, SystemClock

SEED = Path(__file__).resolve().parents[2] / "data" / "seed.json"


def test_seed_is_valid_json_with_expected_sections() -> None:
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    assert {"hospital", "officeHours", "appointmentTypes", "insurance", "faq"} <= seed.keys()


def test_network_is_blocked_by_default() -> None:
    with pytest.raises(SocketBlockedError):
        socket.socket()


def test_real_clock_use_fails_the_test() -> None:
    with pytest.raises(AssertionError, match="real clock"):
        SystemClock().now()


def test_fixed_clock_returns_its_instant() -> None:
    instant = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)
    assert FixedClock(instant).now() == instant


def test_fixed_clock_rejects_naive_datetimes() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        FixedClock(datetime(2026, 12, 7, 9, 0))  # noqa: DTZ001 - the naive value is the point


def test_live_api_key_is_removed_for_offline_tests() -> None:
    assert "ANTHROPIC_API_KEY" not in os.environ
