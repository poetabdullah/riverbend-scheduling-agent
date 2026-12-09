"""Splitting a reply into pieces to speak. Rendering for the ear (codes, dates) comes later."""

from __future__ import annotations

import re

from riverbend.voice.protocol import MAX_TEXT_CHARS

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def sentences(text: str) -> list[str]:
    """The reply as sentences, so the first can start playing while the rest are synthesized.

    A sentence longer than a protocol message is cut at a space (a long code spelled out can be)."""
    pieces: list[str] = []
    for part in (part for part in _SENTENCE_END.split(text.strip()) if part):
        while len(part) > MAX_TEXT_CHARS:
            cut = part.rfind(" ", 0, MAX_TEXT_CHARS)
            if cut <= 0:  # no space to cut at: cut at the limit
                cut = MAX_TEXT_CHARS
            pieces.append(part[:cut])
            part = part[cut:].lstrip()
        pieces.append(part)
    return pieces
