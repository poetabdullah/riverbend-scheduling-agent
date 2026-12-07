"""The versioned system prompt lives in its own file (A-20)."""

from __future__ import annotations

from importlib import resources

PROMPT_VERSION = "system_v1"


def load_system_prompt() -> str:
    return resources.files("riverbend.prompts").joinpath(f"{PROMPT_VERSION}.md").read_text("utf-8")
