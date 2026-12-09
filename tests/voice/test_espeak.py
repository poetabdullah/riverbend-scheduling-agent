"""The espeak-ng wrapper against the real library, which ships in the wheel (A-42, R-186, R-193)."""

from __future__ import annotations

import sys

import espeakng_loader
import pytest

from riverbend.voice.worker.engines import load_espeak
from riverbend.voice.worker.espeak import Espeak, EspeakUnavailable


@pytest.fixture(scope="module")
def espeak() -> Espeak:
    return Espeak(espeakng_loader.get_library_path(), espeakng_loader.get_data_path())


NAMES_AND_WORDS = (
    "Siobhan", "Nguyen", "Xiomara", "Mohammed", "Al-Rashid", "O'Neil", "Quigley", "Przybylski",
    "openings", "details", "verified", "visits", "minutes", "that's", "what's", "Riverbend",
    "Aetna", "Cigna", "Humana", "UnitedHealthcare",
)  # fmt: skip


@pytest.mark.parametrize("word", NAMES_AND_WORDS)
def test_a_name_or_word_gets_phonemes_with_a_stress_mark_and_not_its_letters(
    espeak: Espeak, word: str
) -> None:
    phonemes = espeak.phonemes(word)
    letters = len([char for char in word if char.isalpha()])
    assert phonemes
    assert phonemes == phonemes.strip()
    assert "\u02c8" in phonemes or "\u02cc" in phonemes  # a stress mark: it is said as a word
    assert len(phonemes.replace("^", "")) < 3 * letters  # not a string of letter names


def test_a_plural_keeps_its_ending_sound(espeak: Espeak) -> None:
    assert espeak.phonemes("openings").endswith("z")
    assert espeak.phonemes("visits").endswith("s")


def test_an_accented_name_is_read_as_a_word_with_its_ending_sound(espeak: Espeak) -> None:
    assert espeak.phonemes("Jos\u00e9").endswith("e^\u026a")


@pytest.mark.parametrize(
    ("acronym", "letters"), [("ID", "a^\u026ad"), ("US", "\u025bs"), ("MRI", "\u025bm")]
)
def test_an_acronym_in_capitals_is_read_letter_by_letter(
    espeak: Espeak, acronym: str, letters: str
) -> None:
    assert letters in espeak.phonemes(acronym)


@pytest.mark.parametrize(
    ("curly", "straight"),
    [("O\u2019Neil", "O'Neil"), ("what\u2019s", "what's"), ("don\u2019t", "don't")],
)
def test_a_curly_apostrophe_is_read_like_a_straight_one(
    espeak: Espeak, curly: str, straight: str
) -> None:
    assert espeak.phonemes(curly) == espeak.phonemes(straight)


@pytest.mark.parametrize(
    "text",
    [
        "\u674e\u660e",
        "\u0645\u062d\u0645\u062f",
        "\u0418\u0432\u0430\u043d",
        "\U0001f600",
        "\u00b2",
    ],
)
def test_text_in_another_script_or_an_emoji_is_read_aloud_not_dropped(
    espeak: Espeak, text: str
) -> None:
    assert espeak.phonemes(text)


def test_golden_phonemes_are_a_canary_for_a_different_espeak_ng_build(espeak: Espeak) -> None:
    """The only exact-string test: it fails first if the bundled espeak-ng changes (pinned)."""
    assert espeak.phonemes("Siobhan") == "\u0283\u026av\u02c8\u0254\u02d0n"
    assert espeak.phonemes("that's") == "\u00f0\u02c8\u00e6ts"


def test_a_short_phrase_keeps_its_word_breaks(espeak: Espeak) -> None:
    assert " " in espeak.phonemes("good morning")


def test_nothing_gives_nothing_and_the_same_word_gives_the_same_phonemes(espeak: Espeak) -> None:
    assert espeak.phonemes("") == ""
    assert espeak.phonemes("Xiomara") == espeak.phonemes("Xiomara")


def test_a_diphthong_is_tied_with_a_caret_for_the_converter(espeak: Espeak) -> None:
    assert "^" in espeak.phonemes("time")


def test_a_library_that_cannot_be_loaded_is_reported_plainly() -> None:
    with pytest.raises(EspeakUnavailable, match="cannot load espeak-ng"):
        Espeak("/no/such/libespeak-ng.dylib", espeakng_loader.get_data_path())


def test_a_voice_that_does_not_exist_is_reported_plainly() -> None:
    with pytest.raises(EspeakUnavailable, match="no voice"):
        Espeak(
            espeakng_loader.get_library_path(), espeakng_loader.get_data_path(), voice="xx-nowhere"
        )


def test_a_missing_espeakng_loader_package_is_reported_as_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "espeakng_loader", None)  # an import now fails
    with pytest.raises(EspeakUnavailable, match="not installed"):
        load_espeak()


def test_the_real_library_loads_through_the_engine_helper() -> None:
    assert load_espeak().phonemes("hello")
