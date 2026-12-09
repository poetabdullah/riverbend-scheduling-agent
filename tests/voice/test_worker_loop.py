"""The worker's message loop with fake engines over in-memory streams (R-163, R-165)."""

from __future__ import annotations

import io
import time

from riverbend.voice import protocol as p
from riverbend.voice.turns import TurnConfig
from riverbend.voice.worker.loop import WorkerLoop
from tests.voice.fakes import FakeStt, FakeTts, FakeVad, silence_frame, speech_frame

TURNS = TurnConfig(silence_ms=160, min_utterance_ms=64, pre_roll_ms=0)
HELLO = p.encode(p.Hello(version=p.PROTOCOL_VERSION))


def run_loop(
    *frames: bytes, stt: FakeStt | None = None, tts: FakeTts | None = None, hello: bool = True
) -> tuple[int, list[tuple[p.Message, bytes]]]:
    source = io.BytesIO((HELLO if hello else b"") + b"".join(frames))
    sink = io.BytesIO()
    loop = WorkerLoop(
        source,
        sink,
        vad=FakeVad(),
        stt=stt or FakeStt(),
        tts=tts or FakeTts(),
        turns=TURNS,
        clock=time.perf_counter,
    )
    code = loop.run()
    out = io.BytesIO(sink.getvalue())
    messages = []
    while (body := p.read_body(out)) is not None:
        messages.append(p.decode_from_worker(body))
    return code, messages


def kinds(messages: list[tuple[p.Message, bytes]]) -> list[str]:
    return [message.type for message, _ in messages]


def audio(*pieces: bytes) -> bytes:
    return b"".join(p.encode(p.Audio(), piece) for piece in pieces)


def test_the_worker_answers_hello_with_ready_and_exits_cleanly_at_the_end_of_input() -> None:
    code, messages = run_loop()
    assert code == 0
    ready = messages[0][0]
    assert isinstance(ready, p.Ready)
    assert (ready.version, ready.stt, ready.tts, ready.tts_sample_rate) == (
        p.PROTOCOL_VERSION,
        "fake-stt",
        "fake-tts",
        24_000,
    )


def test_a_different_version_is_refused_and_the_worker_stops() -> None:
    source = io.BytesIO(p.encode(p.Hello(version=99)))
    sink = io.BytesIO()
    loop = WorkerLoop(
        source, sink, vad=FakeVad(), stt=FakeStt(), tts=FakeTts(), turns=TURNS, clock=time.monotonic
    )
    assert loop.run() == 2
    message, _ = p.decode_from_worker(sink.getvalue()[4:])
    assert isinstance(message, p.WorkerError)
    assert message.code == "version_mismatch"


def test_the_first_message_must_be_hello() -> None:
    code, messages = run_loop(p.encode(p.Reset()), hello=False)
    assert code == 2
    assert kinds(messages) == ["error"]


def test_no_input_at_all_is_a_quiet_failure() -> None:
    code, messages = run_loop(hello=False)
    assert (code, messages) == (2, [])


def test_speech_then_silence_gives_a_transcript_of_the_whole_utterance() -> None:
    stt = FakeStt(["book a visit"])
    code, messages = run_loop(
        audio(speech_frame() * 4, silence_frame() * 6, silence_frame() * 2), stt=stt
    )
    assert code == 0
    assert kinds(messages) == ["ready", "speech_start", "transcript"]
    transcript = messages[2][0]
    assert isinstance(transcript, p.Transcript)
    assert (transcript.turn_id, transcript.text) == (1, "book a visit")
    assert transcript.audio_ms == stt.heard[0] // 32  # 16 bytes per millisecond at 16 kHz


def test_audio_cut_into_odd_sized_pieces_is_put_back_into_frames() -> None:
    stream = speech_frame() * 4 + silence_frame() * 8
    pieces = [stream[i : i + 700] for i in range(0, len(stream), 700)]
    code, messages = run_loop(audio(*pieces), stt=FakeStt(["ok"]))
    assert code == 0
    assert kinds(messages).count("transcript") == 1


def test_a_click_is_reported_as_discarded_and_not_transcribed() -> None:
    stt = FakeStt(["never used"])
    _, messages = run_loop(audio(speech_frame(), silence_frame() * 8), stt=stt)
    assert kinds(messages) == ["ready", "speech_start", "turn_discarded"]
    assert stt.heard == []


def test_push_to_talk_transcribes_between_press_and_release() -> None:
    stt = FakeStt(["held"])
    code, messages = run_loop(
        p.encode(p.SetMode(mode="ptt")),
        p.encode(p.Ptt(state="down")),
        audio(silence_frame() * 6),
        p.encode(p.Ptt(state="up")),
        stt=stt,
    )
    assert code == 0
    assert kinds(messages) == ["ready", "speech_start", "transcript"]
    assert stt.heard == [6 * 1024]


def test_reset_forgets_half_heard_speech() -> None:
    stt = FakeStt(["late"])
    _, messages = run_loop(
        audio(speech_frame() * 4), p.encode(p.Reset()), audio(silence_frame() * 8), stt=stt
    )
    assert "transcript" not in kinds(messages)


def test_a_failed_recognition_is_reported_and_the_worker_carries_on() -> None:
    stt = FakeStt(["fail"])
    code, messages = run_loop(audio(speech_frame() * 4, silence_frame() * 8), stt=stt)
    assert code == 0
    error = messages[-1][0]
    assert isinstance(error, p.WorkerError)
    assert error.code == "stt_failed"


def test_synthesis_streams_audio_then_reports_the_timings() -> None:
    tts = FakeTts(bytes_per_word=480)
    _, messages = run_loop(p.encode(p.Synthesize(id=3, text="Your visit is booked.")), tts=tts)
    assert kinds(messages) == [
        "ready",
        "audio_out",
        "audio_out",
        "audio_out",
        "audio_out",
        "synth_done",
    ]
    chunk = messages[1]
    assert isinstance(chunk[0], p.AudioOut)
    assert chunk[0].id == 3
    assert len(chunk[1]) == 480
    done = messages[-1][0]
    assert isinstance(done, p.SynthDone)
    assert done.id == 3
    assert done.audio_ms == 4 * 240 * 1000 // 24_000


def test_a_large_piece_of_audio_is_split_into_frames_under_the_limit() -> None:
    tts = FakeTts(bytes_per_word=600_000)
    _, messages = run_loop(p.encode(p.Synthesize(id=1, text="word")), tts=tts)
    sizes = [len(payload) for message, payload in messages if isinstance(message, p.AudioOut)]
    assert sizes == [256 * 1024, 256 * 1024, 600_000 - 2 * 256 * 1024]


def test_a_failed_synthesis_is_reported_with_its_request_id() -> None:
    _, messages = run_loop(p.encode(p.Synthesize(id=9, text="explode now")))
    error = messages[-1][0]
    assert isinstance(error, p.WorkerError)
    assert (error.code, error.id) == ("tts_failed", 9)


def test_a_malformed_message_is_reported_and_the_stream_goes_on() -> None:
    bad = b"\x00\x00\x00\x0a\x00\x08notjson!"
    code, messages = run_loop(bad, p.encode(p.Synthesize(id=1, text="hi")))
    assert code == 0
    assert kinds(messages) == ["ready", "error", "audio_out", "synth_done"]


def test_a_stream_cut_inside_a_frame_ends_the_worker_with_an_error() -> None:
    code, messages = run_loop(p.encode(p.Synthesize(id=1, text="hello there"))[:9])
    assert code == 2
    error = messages[-1][0]
    assert isinstance(error, p.WorkerError)
    assert error.code == "truncated"


def test_shutdown_stops_the_loop_and_ignores_what_follows() -> None:
    code, messages = run_loop(p.encode(p.Shutdown()), p.encode(p.Synthesize(id=1, text="hi")))
    assert (code, kinds(messages)) == (0, ["ready"])


def test_a_second_hello_is_not_valid_mid_stream() -> None:
    _, messages = run_loop(HELLO)
    error = messages[-1][0]
    assert isinstance(error, p.WorkerError)
    assert error.code == "unexpected_message"
