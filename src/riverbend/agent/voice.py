"""Voice-ready replies (R-132): plain sentences a text-to-speech engine can read aloud.

Two different things are measured. Markdown (a list, heading, table, bold or code) would be read
out as symbols or dropped, so it is a defect: the evals fail on it. Length is a target: a reply of
more than three sentences is counted so it can be watched, but never fails a run.
"""

from __future__ import annotations

import re

MAX_SENTENCES = 3
_MARKDOWN = re.compile(r"(^|\n)\s*(?:[-*\u2022]\s|#{1,6}\s|\d+[.)]\s|>\s)|\*\*|__|`|\|")


def has_markdown(reply: str) -> bool:
    return _MARKDOWN.search(reply) is not None


def sentence_count(reply: str) -> int:
    return len([s for s in re.split(r"(?<=[.!?])\s+", reply.strip()) if s])


def over_length_target(reply: str) -> bool:
    return sentence_count(reply) > MAX_SENTENCES


def voice_problems(reply: str) -> list[str]:
    """What would sound wrong or look odd when spoken; empty means the reply is voice-ready."""
    problems: list[str] = []
    if has_markdown(reply):
        problems.append("contains markdown (a list marker, heading, table, bold or code)")
    if over_length_target(reply):
        problems.append(f"{sentence_count(reply)} sentences (aim for {MAX_SENTENCES} or fewer)")
    return problems
