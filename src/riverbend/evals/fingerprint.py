"""Which prompt and tools a cassette was recorded with, and whether that is still the current one.

A cassette replays recorded model replies, so it is only evidence about the agent that produced
them. Each cassette stores the hash of the system prompt and of the tool definitions it was
recorded against. Replay fails when either differs from the current ones, so the prompt cannot be
edited without the suite saying which recordings no longer apply. The one exception is an explicit
manifest naming scenarios recorded under a specific earlier revision (kept in prompts/history/).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from riverbend.agent.prompt import load_system_prompt
from riverbend.agent.tools import tool_definitions
from riverbend.evals.cassette import HASH_PREFIX, Cassette


def short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def prompt_hash(prompt: str | None = None) -> str:
    return short_hash(load_system_prompt() if prompt is None else prompt)


def tools_hash(type_ids: Sequence[str]) -> str:
    definitions = tool_definitions(list(type_ids))
    return short_hash(json.dumps(definitions, sort_keys=True, separators=(",", ":")))


@dataclass(frozen=True)
class AllowedPrevious:
    """Scenarios recorded under one named earlier revision of the prompt, and why that is kept."""

    prompt_hash: str
    history_file: str
    reason: str
    scenarios: frozenset[str]

    @classmethod
    def load(cls, path: Path) -> AllowedPrevious:
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            str(data["prompt_hash"]).removeprefix(HASH_PREFIX),
            str(data["history_file"]),
            str(data["reason"]),
            frozenset(data["scenarios"]),
        )


def cassette_problem(
    cassette: Cassette,
    current_prompt: str,
    current_tools: str,
    allowed: AllowedPrevious,
) -> str | None:
    """Why this cassette is not valid evidence for the current agent, or None if it is.

    Valid means: recorded against the current tools, and against either the current prompt or,
    for a scenario the manifest names, exactly the manifest's earlier revision. Anything else
    (including every future prompt edit) is a failure.
    """
    if cassette.tools_hash != current_tools:
        return (
            f"{cassette.scenario}: recorded with tools {cassette.tools_hash}, "
            f"current tools are {current_tools}; the tool definitions changed"
        )
    if cassette.prompt_hash == current_prompt:
        return None
    if cassette.scenario in allowed.scenarios and cassette.prompt_hash == allowed.prompt_hash:
        return None
    return (
        f"{cassette.scenario}: recorded with prompt {cassette.prompt_hash}, current prompt is "
        f"{current_prompt}; the prompt changed and the cassette is not in the allowed manifest"
    )


def revision_note(cassette: Cassette, current_prompt: str) -> str:
    """One line for a transcript header: which prompt revision the recording used."""
    if cassette.prompt_hash == current_prompt:
        return f"`{cassette.prompt_hash}` (the current prompt)"
    return (
        f"`{cassette.prompt_hash}` (an earlier revision; it differs from the current prompt only "
        "by rule 7 and the handoff-brevity line, see `prompts/history/` and `docs/TESTING.md`)"
    )
