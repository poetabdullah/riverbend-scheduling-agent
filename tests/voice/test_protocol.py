"""The worker protocol (A-33, R-163): golden frames pin the bytes; bad input is refused."""

from __future__ import annotations

import io
import json
import struct
from pathlib import Path

import pytest

from riverbend.voice import protocol as p
from riverbend.voice.errors import ProtocolError

GOLDEN = json.loads((Path(__file__).parent / "golden_frames.json").read_text(encoding="utf-8"))
MESSAGES: dict[str, tuple[p.Message, bytes]] = {
    "hello": (p.Hello(version=2), b""),
    "audio": (p.Audio(), b"\x01\x02\x03\x04"),
    "mode": (p.SetMode(mode="ptt"), b""),
    "ptt_down": (p.Ptt(state="down"), b""),
    "reset": (p.Reset(), b""),
    "synthesize": (p.Synthesize(id=7, text="Hello there."), b""),
    "cancel_one": (p.Cancel(id=7), b""),
    "cancel_all": (p.Cancel(), b""),
    "shutdown": (p.Shutdown(), b""),
    "ready": (p.Ready(version=2, stt="s", tts="t", tts_sample_rate=24000), b""),
    "speech_start": (p.SpeechStart(), b""),
    "speech_confirmed": (p.SpeechConfirmed(voiced_ms=320), b""),
    "transcript": (p.Transcript(turn_id=2, text="hi", audio_ms=640, stt_ms=410), b""),
    "turn_discarded": (p.TurnDiscarded(reason="too_short"), b""),
    "audio_out": (p.AudioOut(id=7), b"\x05\x00\x06\x00"),
    "synth_done": (p.SynthDone(id=7, first_audio_ms=550, total_ms=900, audio_ms=1400), b""),
    "synth_cancelled": (
        p.SynthDone(id=7, first_audio_ms=0, total_ms=3, audio_ms=0, cancelled=True),
        b"",
    ),
    "error": (p.WorkerError(code="tts_failed", message="boom", id=7), b""),
}
TO_WORKER = {
    "hello", "audio", "mode", "ptt_down", "reset", "synthesize", "cancel_one", "cancel_all",
    "shutdown",
}  # fmt: skip


def frame(header: bytes, payload: bytes = b"") -> bytes:
    body = struct.pack(">H", len(header)) + header + payload
    return struct.pack(">I", len(body)) + body


def decode(data: bytes, *, to_worker: bool) -> tuple[p.Message, bytes]:
    decoder = p.decode_for_worker if to_worker else p.decode_from_worker
    return decoder(data[4:])


@pytest.mark.parametrize("name", sorted(MESSAGES))
def test_encoding_matches_the_golden_frame_and_decodes_back(name: str) -> None:
    message, payload = MESSAGES[name]
    data = p.encode(message, payload)
    assert data.hex() == GOLDEN[name]
    assert decode(data, to_worker=name in TO_WORKER) == (message, payload)


def test_every_message_type_has_a_golden_frame() -> None:
    assert set(GOLDEN) == set(MESSAGES)


def test_a_payload_on_a_message_that_carries_none_is_refused_both_ways() -> None:
    with pytest.raises(ProtocolError) as sending:
        p.encode(p.Reset(), b"x")
    assert sending.value.code == "unexpected_payload"
    with pytest.raises(ProtocolError) as receiving:
        p.decode_for_worker(frame(b'{"type":"reset"}', b"x")[4:])
    assert receiving.value.code == "unexpected_payload"


def test_an_oversized_frame_is_refused_to_send_and_to_read() -> None:
    with pytest.raises(ProtocolError) as sending:
        p.encode(p.Audio(), bytes(p.MAX_FRAME_BYTES))
    assert sending.value.code == "frame_too_large"
    with pytest.raises(ProtocolError) as reading:
        p.frame_length(struct.pack(">I", p.MAX_FRAME_BYTES + 1))
    assert reading.value.code == "frame_too_large"


@pytest.mark.parametrize(
    ("body", "code"),
    [
        (b"", "bad_header"),
        (b"\x00", "bad_header"),
        (struct.pack(">H", 50) + b"{}", "bad_header"),
        (frame(b"not json")[4:], "bad_header"),
        (frame(b"{}")[4:], "bad_header"),
        (frame(b'{"type":"bogus"}')[4:], "unknown_type"),
        (frame(b'{"type":"reset","extra":1}')[4:], "bad_header"),
        (frame(b'{"type":"synthesize","id":1,"text":""}')[4:], "bad_header"),
        (frame(b'{"type":"mode","mode":"loud"}')[4:], "bad_header"),
    ],
)
def test_a_malformed_message_is_refused_with_a_stable_code(body: bytes, code: str) -> None:
    with pytest.raises(ProtocolError) as problem:
        p.decode_for_worker(body)
    assert problem.value.code == code


def test_a_message_for_the_other_direction_is_refused() -> None:
    with pytest.raises(ProtocolError) as problem:
        p.decode_for_worker(p.encode(p.SpeechStart())[4:])
    assert problem.value.code == "unknown_type"
    with pytest.raises(ProtocolError):
        p.decode_from_worker(p.encode(p.Reset())[4:])


def test_text_longer_than_the_limit_is_refused() -> None:
    with pytest.raises(ValueError, match="at most"):
        p.Synthesize(id=1, text="x" * (p.MAX_TEXT_CHARS + 1))


def test_read_body_reads_frames_then_reports_a_clean_end() -> None:
    stream = io.BytesIO(p.encode(p.Reset()) + p.encode(p.Shutdown()))
    first, second = p.read_body(stream), p.read_body(stream)
    assert first is not None
    assert second is not None
    assert p.decode_for_worker(first)[0] == p.Reset()
    assert p.decode_for_worker(second)[0] == p.Shutdown()
    assert p.read_body(stream) is None


@pytest.mark.parametrize("cut", [2, 10])
def test_read_body_refuses_a_stream_that_ends_inside_a_frame(cut: int) -> None:
    with pytest.raises(ProtocolError) as problem:
        p.read_body(io.BytesIO(p.encode(p.Synthesize(id=1, text="hello there"))[:cut]))
    assert problem.value.code == "truncated"


def test_a_different_protocol_version_is_refused() -> None:
    p.check_version(p.PROTOCOL_VERSION)
    with pytest.raises(ProtocolError) as problem:
        p.check_version(p.PROTOCOL_VERSION + 1)
    assert problem.value.code == "version_mismatch"


def test_a_worker_that_speaks_version_1_is_refused() -> None:
    assert p.PROTOCOL_VERSION == 2
    with pytest.raises(ProtocolError) as problem:
        p.check_version(1)
    assert problem.value.code == "version_mismatch"
