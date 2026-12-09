"""Whatever the agent may say reaches the speech engine as plain words (A-41, R-185).

The seed, every recorded reply and the made-up sentences are rendered and passed through the
guard with a lexicon that knows every word; what is left must be only letters and ordinary
punctuation. Whether the real lexicon then knows each word is checked by `make voice-models-test`.
"""

from __future__ import annotations

import re

from riverbend.voice.rendering import render_for_speech
from riverbend.voice.worker.lexicon import guard_unknown_words
from tests.voice import corpus

SAYABLE = re.compile(r"[A-Za-z ',.?!;:-]*")
AWKWARD = (
    "Suite 4B", "A9E3", "a/b", "(x)", "50% off", "O'Neil-Nguyen", "Jos\u00e9 and Zo\u00eb",
    "call 911 now", "room #12", "it's 98.6\u00b0 outside", "May 5th, 2027", "v2.0",
)  # fmt: skip


def test_the_corpus_is_big_enough_to_mean_something() -> None:
    assert len(corpus.seed_strings()) > 30
    assert len(corpus.recorded_replies()) > 30


def test_everything_a_patient_may_hear_is_plain_words_after_rendering() -> None:
    for text in [*corpus.everything(), *AWKWARD]:
        cleaned = guard_unknown_words(render_for_speech(text), lambda _word: True)
        assert SAYABLE.fullmatch(cleaned), (text, cleaned)
