import json
import socket
from pathlib import Path

import pytest
from pytest_socket import SocketBlockedError

SEED = Path(__file__).resolve().parent.parent / "data" / "seed.json"


def test_seed_is_valid_json_with_expected_sections() -> None:
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    assert {"hospital", "officeHours", "appointmentTypes", "insurance", "faq"} <= seed.keys()


def test_network_is_blocked_by_default() -> None:
    with pytest.raises(SocketBlockedError):
        socket.create_connection(("example.com", 443), timeout=1)
