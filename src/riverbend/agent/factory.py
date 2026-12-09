"""Shared construction of the agent core's collaborators, used by every interface (R-166).

The text CLI and the voice server build the same agent from the same settings; neither imports
the other. Nothing here reads or prints the API key.
"""

from __future__ import annotations

from collections.abc import Mapping

import anthropic
import httpx2 as httpx

from riverbend.agent.model import DEFAULT_MODEL, AnthropicModel, Model
from riverbend.agent.state import DEFAULT_PENDING_TTL_MINUTES

# The API may hold a slowed verification for up to 30 seconds (A-28); the client must wait longer,
# or a slowed patient would be told the system is unreachable.
API_TIMEOUT_SECONDS = 60


def http_client(api_url: str | None) -> httpx.Client:
    if api_url:
        return httpx.Client(base_url=api_url, timeout=API_TIMEOUT_SECONDS)
    from fastapi.testclient import TestClient  # in-process transport: an httpx.Client, no server

    from riverbend.api.app import create_app

    # An unexpected server error becomes a JSON 500 the agent can read, not a crash of the chat.
    return TestClient(create_app(), raise_server_exceptions=False)


def model_name(argument: str | None, environ: Mapping[str, str]) -> str:
    """--model beats RIVERBEND_MODEL, which beats the default (R-136)."""
    return argument or environ.get("RIVERBEND_MODEL") or DEFAULT_MODEL


def pending_ttl_minutes(environ: Mapping[str, str]) -> int:
    """How long a prepared change waits for the patient's yes (PENDING_TTL_MINUTES, R-31)."""
    raw = environ.get("PENDING_TTL_MINUTES", "").strip()
    if not raw:
        return DEFAULT_PENDING_TTL_MINUTES
    if not raw.isdigit() or int(raw) < 1:
        raise ValueError("PENDING_TTL_MINUTES must be a whole number of minutes, at least 1")
    return int(raw)


def anthropic_model(name: str, environ: Mapping[str, str]) -> Model:
    del environ  # the SDK reads the key itself; it is never passed through here
    return AnthropicModel(anthropic.Anthropic(), name)
