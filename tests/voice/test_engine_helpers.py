"""Small pure helpers of the engine file, tested without the models (A-42, R-186)."""

from __future__ import annotations

import numpy as np
import pytest

from riverbend.voice.worker.engines import deliver_whole


def test_audio_returned_in_one_piece_is_handed_over_as_16_bit_pcm() -> None:
    pieces: list[bytes] = []

    def keep(pcm: bytes) -> bool:
        pieces.append(pcm)
        return True

    deliver_whole(np.array([0.0, 0.5, -0.5, 1.5], dtype=np.float32), keep)
    assert len(pieces) == 1
    assert np.frombuffer(pieces[0], dtype="<i2").tolist() == [0, 16383, -16383, 32767]


def test_no_audio_for_a_non_empty_reply_is_an_error_not_silence() -> None:
    with pytest.raises(RuntimeError, match="no audio"):
        deliver_whole(np.array([], dtype=np.float32), lambda _pcm: True)
