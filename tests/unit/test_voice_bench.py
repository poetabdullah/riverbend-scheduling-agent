"""The benchmark script runs against fake engines and prints a well-formed table."""

from __future__ import annotations

import itertools
from pathlib import Path

import pytest
import voice_bench

from tests.voice.fakes import FakeStt, FakeTts


def test_the_table_has_a_row_per_measurement() -> None:
    ticks = itertools.count()
    rows = voice_bench.bench(
        FakeStt(), FakeTts(bytes_per_word=48_000), 3, lambda: next(ticks) * 0.1
    )
    assert [row.split("|")[1].strip() for row in rows[2:]][:3] == [
        "TTS short sentence, first audio",
        "TTS two sentences, first audio",
        "STT, 5 s clip",
    ]
    assert rows[-1].startswith("| peak memory")


def test_a_clip_is_resampled_to_16_khz() -> None:
    assert len(voice_bench.to_16k(bytes(48_000), 24_000)) == 32_000


def test_without_models_it_says_what_to_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert voice_bench.main(["--models", str(tmp_path)]) == 1
    assert "make voice-models" in capsys.readouterr().out
