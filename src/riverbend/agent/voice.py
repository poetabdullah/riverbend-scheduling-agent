"""Voice-ready replies (R-132): plain sentences a text-to-speech engine can read aloud."""

from __future__ import annotations

import re

MAX_SENTENCES = 3
_MARKDOWN = re.compile(r"(^|\n)\s*(?:[-*•]\s|#{1,6}\s|\d+[.)]\s|>\s)|\*\*|__|`|\|")


def voice_problems(reply: str) -> list[str]:
    """What would sound wrong or look odd when spoken; empty means the reply is voice-ready."""
    problems: list[str] = []
    if _MARKDOWN.search(reply):
        problems.append("contains markdown (a list marker, heading, table, bold or code)")
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", reply.strip()) if s]
    if len(sentences) > MAX_SENTENCES:
        problems.append(f"{len(sentences)} sentences (aim for {MAX_SENTENCES} or fewer)")
    return problems
