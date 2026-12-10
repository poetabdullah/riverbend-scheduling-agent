"""The pure parts of the recogniser comparison: word error rate and the table."""

from __future__ import annotations

import pytest
from voice_stt_eval import SNR_LEVELS, table, wer, words


def test_words_ignore_case_punctuation_and_hyphens() -> None:
    assert words("Follow-up visit, next week!") == ["follow", "up", "visit", "next", "week"]


@pytest.mark.parametrize(
    ("reference", "heard", "expected"),
    [
        ("book a visit", "book a visit", 0.0),
        ("book a visit", "book visit", 1 / 3),  # one word missing
        ("book a visit", "book a big visit", 1 / 3),  # one word added
        ("book a visit", "cook a visit", 1 / 3),  # one word wrong
        ("book a visit", "", 1.0),
        ("", "", 0.0),
        ("", "anything", 1.0),
    ],
)
def test_word_error_rate_counts_edits_per_reference_word(
    reference: str, heard: str, expected: float
) -> None:
    assert wer(reference, heard) == pytest.approx(expected)


def test_the_table_has_a_row_per_model_with_each_noise_level_and_the_mean_time() -> None:
    rows = {"model-a": dict.fromkeys(SNR_LEVELS, (0.05, 300.0))}
    lines = table(rows)
    assert lines[0].startswith("| Model |")
    assert lines[2].startswith("| model-a | 5.0% WER |")
    assert lines[2].endswith("| 300 ms |")
