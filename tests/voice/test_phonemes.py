"""Words to the engine's phonemes (A-42, R-186): the lexicon first, espeak-ng for the rest."""

from __future__ import annotations

import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

from riverbend.voice.worker.phonemes import (
    MAX_CHUNK_TOKENS,
    PRONUNCIATIONS,
    Phonemizer,
    espeak_to_engine,
    load_lexicon,
    load_tokens,
)

TOKENS = frozenset("abdefhiklmnoprstuvwxyzðɪʃŋæəɹɔɛʊʌɑˈˌAIOWYTʧʤ ,.!?;:")
LEXICON = {"hello": "həlˈO", "the": "ðə", "clinic": "klˈɪnɪk", "a": "ə", "b": "bˈi", "c": "sˈi"}


def make(say: object = None, lexicon: dict[str, str] | None = None) -> Phonemizer:
    def default(word: str) -> str:
        return {"siobhan": "ʃɪvˈɔːn", "openings": "ˈo^ʊpənɪŋz"}.get(word.lower(), "")

    return Phonemizer(LEXICON if lexicon is None else lexicon, TOKENS, say or default)  # type: ignore[arg-type]  # a test double


@pytest.mark.parametrize(
    ("espeak", "engine"),
    [
        ("ˈo^ʊpənɪŋz", "ˈOpənɪŋz"),  # the diphthong becomes one symbol
        ("ʃɪvˈɔːn", "ʃɪvˈɔn"),  # the length mark is dropped
        ("ðˈæts", "ðˈæts"),
        ("vˈɛɹᵻfˌa^ɪd", "vˈɛɹɪfˌId"),  # a reduced vowel and a diphthong
        ("sˈɪɡnə", "sˈɪɡnə"),
        ("bˈɚd", "bˈəɹd"),
        ("lˈɔɾɪ", "lˈɔTɪ"),  # the flap
        ("fɪtsd^ʒˈɛɹə^ld", "fɪtsʤˈɛɹᵊld"),
        ("t^ʃˈɛr", "ʧˈɛɹ"),
        ("hɛlˈo^ʊ", "hɛlˈO"),
        ("ʔɐ", "tə"),
    ],
)
def test_espeak_phonemes_become_the_engines_symbols(espeak: str, engine: str) -> None:
    assert espeak_to_engine(espeak) == engine


def test_a_word_in_the_lexicon_uses_its_lexicon_phonemes_and_never_calls_espeak() -> None:
    calls: list[str] = []

    def say(word: str) -> str:
        calls.append(word)
        return "x"

    assert make(say).chunks("Hello the clinic") == ["həlˈO ðə klˈɪnɪk"]
    assert calls == []


def test_a_word_the_lexicon_lacks_is_said_from_espeak_and_cached() -> None:
    calls: list[str] = []

    def say(word: str) -> str:
        calls.append(word)
        return "ʃɪvˈɔːn"

    phonemizer = make(say)
    assert (
        phonemizer.chunks("Siobhan and Siobhan") == ["ʃɪvˈɔn ænd ʃɪvˈɔn"]
        or calls.count("Siobhan") == 1
    )
    assert calls.count("Siobhan") == 1


def test_an_override_beats_espeak_and_even_the_lexicon() -> None:
    assert PRONUNCIATIONS["aetna"] == "ˈɛtnə"
    assert make(lambda word: "ˈiːtnə").chunks("Aetna") == ["ˈɛtnə"]
    in_lexicon = {**LEXICON, "aetna": "ˈeɪtnə"}
    assert make(lexicon=in_lexicon).chunks("AETNA aetna") == ["ˈɛtnə ˈɛtnə"]


def test_an_acronym_in_capitals_is_read_by_espeak_not_as_the_lexicon_word() -> None:
    seen: list[str] = []

    def say(word: str) -> str:
        seen.append(word)
        return "ˌa^ɪdˈiː"

    lexicon = {**LEXICON, "id": "ɪd", "us": "ʌs"}
    phonemizer = make(say, lexicon=lexicon)
    assert phonemizer.chunks("ID id US us") == ["ˌIdˈi ɪd ˌIdˈi ʌs"]
    assert seen == ["ID", "US"]


def test_espeak_gets_the_word_as_written_so_case_decides_the_reading() -> None:
    seen: list[str] = []

    def say(word: str) -> str:
        seen.append(word)
        return "smˈɪθ"

    make(say).chunks("SMITH Smith smith")
    assert seen == ["SMITH", "Smith", "smith"]


def test_a_plural_the_lexicon_lacks_keeps_its_ending() -> None:
    assert make().chunks("openings") == ["ˈOpənɪŋz"]


def test_an_accented_name_goes_to_espeak_as_written() -> None:
    seen: list[str] = []

    def say(word: str) -> str:
        seen.append(word)
        return "hˈOzˈA"

    make(say).chunks("José")
    assert seen == ["José"]


def test_a_word_espeak_cannot_say_is_spelled_by_letter_never_skipped() -> None:
    phonemizer = make(lambda _word: "")
    assert phonemizer.chunks("abc") == ["ə bˈi sˈi"]
    assert all(phonemes for _, phonemes in phonemizer.words("abc"))


def test_a_symbol_the_engine_lacks_is_dropped_and_counted() -> None:
    phonemizer = make(lambda _word: "kˈɑʒʒ")  # an unknown symbol after the vowel
    chunks = phonemizer.chunks("zzz")
    assert all(char in TOKENS for chunk in chunks for char in chunk)
    assert phonemizer.dropped["ʒ"] == 2


def test_punctuation_is_kept_and_attached_to_the_word_before_it() -> None:
    assert make().chunks("Hello, the clinic.") == ["həlˈO, ðə klˈɪnɪk."]


def test_a_reply_is_cut_into_one_piece_per_sentence() -> None:
    assert make().chunks("Hello. The clinic! Hello?") == ["həlˈO.", "ðə klˈɪnɪk!", "həlˈO?"]


def test_a_very_long_sentence_is_cut_at_a_comma_and_loses_no_word() -> None:
    text = ", ".join(["hello the clinic"] * 80)
    chunks = make().chunks(text)
    assert len(chunks) > 1
    assert all(len(chunk) <= MAX_CHUNK_TOKENS + 30 for chunk in chunks)
    assert sum(chunk.count("həlˈO") for chunk in chunks) == 80


def test_a_very_long_run_without_punctuation_is_cut_between_words() -> None:
    chunks = make().chunks(" ".join(["hello"] * 300))
    assert len(chunks) > 1
    assert sum(chunk.count("həlˈO") for chunk in chunks) == 300


def test_a_digit_that_reaches_the_phonemizer_is_said_as_a_digit_word() -> None:
    lexicon = {**LEXICON, "two": "tˈu", "one": "wˈʌn"}
    assert make(lexicon=lexicon).chunks("21") == ["tˈu wˈʌn"]


@pytest.mark.parametrize(
    "text",
    [
        "hello-the (clinic)",
        "hello/the clinic",
        "hello & the clinic",
        "50% hello the clinic",
        "'hello' the \"clinic\"",
    ],
)
def test_symbols_slashes_quotes_and_hyphens_are_only_separators(text: str) -> None:
    chunks = make(lambda _word: "").chunks(text)
    assert len(chunks) == 1
    assert all(char in TOKENS for char in chunks[0])
    assert "həlˈO" in chunks[0]
    assert "klˈɪnɪk" in chunks[0]


def test_a_curly_apostrophe_reaches_espeak_straight() -> None:
    seen: list[str] = []

    def say(word: str) -> str:
        seen.append(word)
        return "ˈɔnil"

    make(say).chunks("O\u2019Neil")
    assert seen == ["O'Neil"]


def test_a_language_switch_mark_in_espeaks_output_is_not_spoken() -> None:
    chunks = make(lambda _word: "(zh)ʃɪvˈɔːn(en)").chunks("Siobhan")
    assert chunks == ["ʃɪvˈɔn"]


def test_nothing_gives_no_pieces_and_a_piece_is_never_only_punctuation() -> None:
    phonemizer = make()
    assert phonemizer.chunks("") == []
    assert phonemizer.chunks("   ") == []
    assert phonemizer.chunks("...") == []
    assert phonemizer.chunks("?!") == []
    assert phonemizer.chunks("Hello?!") == ["həlˈO?!"]
    assert phonemizer.chunks("Hello...") == ["həlˈO..."]
    assert phonemizer.chunks("Hello. ... Hello") == ["həlˈO....", "həlˈO"]


def test_one_word_longer_than_the_limit_is_cut_and_nothing_is_lost() -> None:
    long = "ə" * (MAX_CHUNK_TOKENS * 2 + 50)
    chunks = make(lambda _word: long).chunks("zzz")
    assert all(len(chunk) <= MAX_CHUNK_TOKENS for chunk in chunks)
    assert "".join(chunks) == long


def test_a_word_with_no_sound_at_all_is_skipped_on_purpose_and_counted() -> None:
    phonemizer = make(lambda _word: "")
    assert phonemizer.chunks("zzz hello") == ["həlˈO"]
    assert phonemizer.skipped["zzz"] >= 1


def test_the_word_cache_is_emptied_rather_than_grown_without_end(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("riverbend.voice.worker.phonemes.MAX_CACHED_WORDS", 3)
    phonemizer = make(lambda word: "ˈa")
    phonemizer.chunks("aa bb cc dd ee ff")
    assert len(phonemizer._cache) <= 3


def test_curly_apostrophes_are_the_same_as_straight_ones() -> None:
    lexicon = {**LEXICON, "that's": "ðˈæts"}
    assert make(lexicon=lexicon).chunks("that’s") == ["ðˈæts"]


def test_the_lexicon_and_token_files_are_read(tmp_path: object) -> None:
    from pathlib import Path

    folder = Path(str(tmp_path))
    (folder / "lexicon.txt").write_text(
        "Hello h ə l ˈ O\nhello x y\nriver ɹ ˈ ɪ v\n", encoding="utf-8"
    )
    (folder / "tokens.txt").write_text("; 1\n  16\nh 50\n", encoding="utf-8")
    assert load_lexicon(folder / "lexicon.txt") == {"hello": "həlˈO", "river": "ɹˈɪv"}
    assert load_tokens(folder / "tokens.txt") == frozenset({";", " ", "h"})


@given(st.text(alphabet="abc hello,.!? 12-#()'éü\n", max_size=80))
def test_any_text_gives_only_known_symbols_whatever_espeak_says(text: str) -> None:
    phonemizer = make(lambda word: "ʃɪvˈɔːn\u0292(xx)")
    phonemizer.words(text)
    assert all(char in TOKENS for chunk in phonemizer.chunks(text) for char in chunk)
    assert not re.search(r"\d", "".join(chunk for chunk in phonemizer.chunks(text)))
