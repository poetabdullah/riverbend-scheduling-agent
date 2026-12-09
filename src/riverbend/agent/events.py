"""Product events and audit entries with no PII (R-55, R-133)."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from riverbend.domain.verification import session_fingerprint

audit_log = logging.getLogger("riverbend.audit")
event_log = logging.getLogger("riverbend.events")

FLOW_STARTED = "flow_started"
FLOW_COMPLETED = "flow_completed"
FLOW_ABANDONED = "flow_abandoned"
HANDOFF = "handoff"
SAFETY_TRIGGER = "safety_trigger"
REPLY_HAS_MARKDOWN = "reply_has_markdown"  # a defect: the evals fail on it
REPLY_LENGTH_OVER_TARGET = "reply_length_over_target"  # a target, counted but never a gate
REPLY_INTERRUPTED = "reply_interrupted"  # the patient talked over a reply (voice, A-43)
READ_BACK_REPEATED = "read_back_repeated"  # an interrupted read-back was said again
CODE_NOT_DELIVERED = "code_not_delivered"  # a confirmation code the patient never heard in full
TURN_MERGED = "turn_merged"  # speech while thinking: two utterances became one turn


def initials(name: str) -> str:
    return " ".join(f"{part[0].upper()}." for part in name.split() if part)


def redact(arguments: Mapping[str, Any]) -> dict[str, Any]:
    """Arguments safe to log: names become initials, dates of birth and codes are masked."""
    safe: dict[str, Any] = {}
    for key, value in arguments.items():
        if key == "name":
            safe[key] = initials(str(value))
        elif key == "date_of_birth":
            safe[key] = "****-**-**"
        elif key == "code":
            safe[key] = "****"
        else:
            safe[key] = value
    return safe


@dataclass
class EventLog:
    """Keeps events in memory (for tests and the CLI summary) and writes them to `logging`."""

    events: list[dict[str, Any]] = field(default_factory=list)

    def record(self, event: str, session_id: str, **fields: Any) -> None:
        entry = {"event": event, "session": session_fingerprint(session_id), **fields}
        self.events.append(entry)
        event_log.info("%s", entry)

    def names(self) -> list[str]:
        return [e["event"] for e in self.events]
