"""Plain-language descriptions for read-backs: weekday, day month, time and zone (A-16)."""

from __future__ import annotations

from datetime import time

from riverbend.domain.config import ClinicConfig
from riverbend.domain.types import Slot


def describe_time(clock_time: time) -> str:
    suffix = "AM" if clock_time.hour < 12 else "PM"
    return f"{clock_time.hour % 12 or 12}:{clock_time.minute:02d} {suffix}"


def describe_slot(config: ClinicConfig, slot: Slot) -> str:
    """For example "Tuesday 8 December at 9:00 AM MST". Always the hospital's local time."""
    local = slot.start.astimezone(config.zone)
    return f"{local:%A} {local.day} {local:%B} at {describe_time(local.time())} {local.tzname()}"


def describe_hours(config: ClinicConfig) -> list[str]:
    lines = []
    for day, hours in config.weekly_hours.items():
        if hours is None:
            lines.append(f"{day.capitalize()}: closed")
        else:
            lines.append(
                f"{day.capitalize()}: {describe_time(hours.open)} to {describe_time(hours.close)}"
            )
    return lines
