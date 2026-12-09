"""Splitting a reply into pieces to speak. Rendering for the ear (codes, dates) comes later."""

from __future__ import annotations

import re

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def sentences(text: str) -> list[str]:
    """The reply as sentences, so the first can start playing while the rest are synthesized."""
    return [part for part in _SENTENCE_END.split(text.strip()) if part]
