"""Splitting a reply into pieces to synthesize (R-185)."""

from __future__ import annotations

from riverbend.voice.protocol import MAX_TEXT_CHARS
from riverbend.voice.speech import sentences


def test_a_reply_is_split_into_sentences() -> None:
    assert sentences("One here. Two there? Three!") == ["One here.", "Two there?", "Three!"]


def test_an_empty_reply_has_no_pieces() -> None:
    assert sentences("  ") == []


def test_a_sentence_too_long_for_one_message_is_cut_at_a_space() -> None:
    long = " ".join(["word"] * 700)
    pieces = sentences(long)
    assert len(pieces) > 1
    assert all(len(piece) <= MAX_TEXT_CHARS for piece in pieces)
    assert " ".join(pieces) == long


def test_a_run_with_no_space_is_cut_at_the_limit_and_nothing_is_lost() -> None:
    text = "x" * 5000
    pieces = sentences(text)
    assert all(len(piece) <= MAX_TEXT_CHARS for piece in pieces)
    assert "".join(pieces) == text
