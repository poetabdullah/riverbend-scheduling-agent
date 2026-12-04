"""Read settings from environment variables (documented in .env.example)."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from riverbend.domain.config import Settings

DEFAULT_DB_PATH = Path("data/riverbend.db")
DEFAULT_SEED_PATH = Path("data/seed.json")

_INT_SETTINGS = {
    "SLOT_CAPACITY": "slot_capacity",
    "MIN_NOTICE_MINUTES": "min_notice_minutes",
    "BOOKING_WINDOW_DAYS": "booking_window_days",
    "MAX_UPCOMING_PER_PATIENT": "max_upcoming_per_patient",
    "MAX_BOOKINGS_PER_SESSION": "max_bookings_per_session",
    "GRANT_TTL_MINUTES": "grant_ttl_minutes",
    "SESSION_ATTEMPT_LIMIT": "session_attempt_limit",
    "GLOBAL_FAILURES_PER_MINUTE": "global_failures_per_minute",
}


def settings_from_env(environ: Mapping[str, str]) -> Settings:
    values = {field: int(environ[name]) for name, field in _INT_SETTINGS.items() if name in environ}
    return Settings(**values)


def db_path_from_env(environ: Mapping[str, str]) -> Path:
    return Path(environ.get("RIVERBEND_DB_PATH", str(DEFAULT_DB_PATH)))


def seed_path_from_env(environ: Mapping[str, str]) -> Path:
    return Path(environ.get("RIVERBEND_SEED_PATH", str(DEFAULT_SEED_PATH)))
