"""Whatever the agent may say reaches the speech engine as phonemes, none skipped (A-42, R-186).

The seed, every recorded reply and the made-up sentences are rendered, then phonemized with the
real espeak-ng library (it ships in the wheel) and an empty lexicon, so every word has to come from
espeak-ng. Every word must get phonemes. Whether each phoneme is a symbol of the real engine is
checked by `make voice-models-test`, which has the engine's token file.
"""

from __future__ import annotations

import re

import espeakng_loader

from riverbend.voice.rendering import render_for_speech
from riverbend.voice.worker.espeak import Espeak
from riverbend.voice.worker.phonemes import Phonemizer
from tests.voice import corpus

EVERYTHING = frozenset(chr(code) for code in range(0x20, 0x400))  # any plain or IPA symbol
AWKWARD = (
    "Suite 4B", "A9E3", "a/b", "(x)", "50% off", "O'Neil-Nguyen", "Jos\u00e9 and Zo\u00eb",
    "call 911 now", "room #12", "it's 98.6\u00b0 outside", "May 5th, 2027", "v2.0",
    "Siobhan Nguyen Xiomara Quigley Mohammed Al-Rashid", "openings details verified visits",
)  # fmt: skip


def phonemizer() -> Phonemizer:
    espeak = Espeak(espeakng_loader.get_library_path(), espeakng_loader.get_data_path())
    return Phonemizer({}, EVERYTHING, espeak.phonemes)


def test_the_corpus_is_big_enough_to_mean_something() -> None:
    assert len(corpus.seed_strings()) > 30
    assert len(corpus.recorded_replies()) > 30


def test_every_word_a_patient_may_hear_gets_phonemes_from_espeak() -> None:
    said = phonemizer()
    for text in [*corpus.everything(), *AWKWARD]:
        rendered = render_for_speech(text)
        assert all(phonemes for _, phonemes in said.words(rendered)), text
        assert not re.search(r"\d", "".join(said.chunks(rendered))), text
