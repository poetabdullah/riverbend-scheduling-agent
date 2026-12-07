"""Recorded model responses for offline eval replay (no secrets, no network, R-73, R-74).

A cassette is the sequence of model replies from one real run of a scenario. Replaying it feeds
the same replies, in order, to the agent while the real API and domain code run in memory, so the
tool sequence, the gates and the state are all genuinely exercised without calling the model.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from riverbend.agent.model import Model, ModelReply, ToolCall, Usage
from riverbend.evals.issued import Generated

# Stored as "sha256:<hex>" so the secrets scan does not take a bare hex digest for a credential.
HASH_PREFIX = "sha256:"


class CassetteExhausted(AssertionError):
    """The agent asked the model for more replies than were recorded."""


def reply_to_dict(reply: ModelReply) -> dict[str, Any]:
    return {
        "text": reply.text,
        "tool_calls": [{"id": c.id, "name": c.name, "input": c.input} for c in reply.tool_calls],
        "usage": {
            "input": reply.usage.input_tokens,
            "output": reply.usage.output_tokens,
            "cache_read": reply.usage.cache_read_tokens,
            "cache_write": reply.usage.cache_write_tokens,
        },
    }


def stable_ids(replies: Sequence[ModelReply]) -> tuple[ModelReply, ...]:
    """Replace the model's random tool-call ids with toolu_1, toolu_2, ... in order.

    Replay only needs ids that are unique and used consistently, and random ids would look like
    secrets to the secrets scan and make recordings differ for no reason.
    """
    counter = 0
    renamed = []
    for reply in replies:
        calls = []
        for call in reply.tool_calls:
            counter += 1
            calls.append(ToolCall(f"toolu_{counter}", call.name, call.input))
        renamed.append(ModelReply(reply.text, tuple(calls), reply.usage))
    return tuple(renamed)


def reply_from_dict(data: dict[str, Any]) -> ModelReply:
    usage = data.get("usage", {})
    return ModelReply(
        text=str(data["text"]),
        tool_calls=tuple(
            ToolCall(c["id"], c["name"], dict(c["input"])) for c in data["tool_calls"]
        ),
        usage=Usage(
            usage.get("input", 0),
            usage.get("output", 0),
            usage.get("cache_read", 0),
            usage.get("cache_write", 0),
        ),
    )


@dataclass(frozen=True)
class Cassette:
    scenario: str
    source: str  # "recorded": a real model run; "no model call": the safety layer answered
    model: str
    patient_turns: tuple[str, ...]
    replies: tuple[ModelReply, ...]
    prompt_hash: str  # the system prompt it was recorded with (see fingerprint.py)
    tools_hash: str  # and the tool definitions
    # What the live tools returned (codes, references). Cassettes made before this field existed
    # have none: their values are read from the recorded replies instead (see issued.py).
    generated: Generated | None = None

    def to_json(self) -> str:
        data: dict[str, Any] = {
            "scenario": self.scenario,
            "source": self.source,
            "model": self.model,
            "prompt_hash": f"{HASH_PREFIX}{self.prompt_hash}",
            "tools_hash": f"{HASH_PREFIX}{self.tools_hash}",
            "patient_turns": list(self.patient_turns),
            "replies": [reply_to_dict(r) for r in self.replies],
        }
        if self.generated is not None:
            data["generated"] = self.generated.to_dict()
        return json.dumps(data, indent=2, ensure_ascii=False) + "\n"

    @classmethod
    def load(cls, path: Path) -> Cassette:
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            scenario=str(data["scenario"]),
            source=str(data["source"]),
            model=str(data["model"]),
            patient_turns=tuple(data["patient_turns"]),
            replies=tuple(reply_from_dict(r) for r in data["replies"]),
            prompt_hash=str(data["prompt_hash"]).removeprefix(HASH_PREFIX),
            tools_hash=str(data["tools_hash"]).removeprefix(HASH_PREFIX),
            generated=Generated.from_dict(data["generated"]) if "generated" in data else None,
        )

    def issued_values(self) -> Generated:
        """The codes and references a replay must hand out: what was recorded, or else what the
        recorded replies quote."""
        if self.generated is not None:
            return self.generated
        return Generated.quoted_in((reply.text for reply in self.replies), self.patient_turns)


@dataclass
class ReplayModel:
    """Returns recorded replies in order; fails loudly when the recording runs out."""

    cassette: Cassette
    _next: int = field(default=0, init=False)

    def complete(
        self,
        *,
        system: str,
        tools: Sequence[dict[str, Any]],
        messages: Sequence[dict[str, Any]],
        allow_tools: bool,
    ) -> ModelReply:
        if self._next >= len(self.cassette.replies):
            raise CassetteExhausted(
                f"{self.cassette.scenario}: no recorded reply for model call {self._next + 1}"
            )
        reply = self.cassette.replies[self._next]
        self._next += 1
        return reply

    @property
    def unused(self) -> int:
        """Recorded replies the run did not consume (a sign the agent behaves differently now)."""
        return len(self.cassette.replies) - self._next


@dataclass
class RecordingModel:
    """Wraps a real model and keeps every reply, so a run can be saved as a cassette."""

    inner: Model
    replies: list[ModelReply] = field(default_factory=list)

    def complete(
        self,
        *,
        system: str,
        tools: Sequence[dict[str, Any]],
        messages: Sequence[dict[str, Any]],
        allow_tools: bool,
    ) -> ModelReply:
        reply = self.inner.complete(
            system=system, tools=tools, messages=messages, allow_tools=allow_tools
        )
        self.replies.append(reply)
        return reply
