"""The worker hears while it speaks and cancels on request (A-43, R-201): live pipes, threads."""

from __future__ import annotations

import io
import os
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import IO

from riverbend.voice import protocol as p
from riverbend.voice.turns import TurnConfig
from riverbend.voice.worker.loop import WorkerLoop
from tests.voice.fakes import FakeStt, FakeTts, FakeVad, silence_frame, speech_frame

TURNS = TurnConfig(silence_ms=160, min_utterance_ms=64, pre_roll_ms=0, barge_in_ms=96)
WAIT = 10.0


class LiveWorker:
    """A WorkerLoop on pipes: `send` writes a frame, `wait_for` reads until a message matches."""

    def __init__(self, tts: FakeTts, stt: FakeStt) -> None:
        self.exited_with: list[int] = []
        self.exited = threading.Event()  # set by the worker's exit hook, after the error is sent
        to_worker_r, self._to_worker_w = os.pipe()
        from_worker_r, from_worker_w = os.pipe()
        self._source = os.fdopen(to_worker_r, "rb")
        self._sink = os.fdopen(from_worker_w, "wb", buffering=0)
        self._inbox: IO[bytes] = os.fdopen(from_worker_r, "rb")
        self._outbox = os.fdopen(self._to_worker_w, "wb", buffering=0)
        self.seen: list[tuple[p.Message, bytes]] = []
        self.exit_code: int | None = None
        loop = WorkerLoop(
            self._source, self._sink, vad=FakeVad(), stt=stt, tts=tts, turns=TURNS,
            clock=time.perf_counter, exit_process=self._record_exit,
        )  # fmt: skip
        self._thread = threading.Thread(target=self._run, args=(loop,), daemon=True)
        self._thread.start()
        self.send(p.Hello(version=p.PROTOCOL_VERSION))
        self.wait_for(lambda m: isinstance(m, p.Ready))

    def _record_exit(self, code: int) -> None:
        self.exited_with.append(code)
        self.exited.set()

    def _run(self, loop: WorkerLoop) -> None:
        self.exit_code = loop.run()
        self._sink.close()

    def send(self, message: p.Message, payload: bytes = b"") -> None:
        self._outbox.write(p.encode(message, payload))

    def say(self, voiced: int, silent: int = 0) -> None:
        for _ in range(voiced):
            self.send(p.Audio(), speech_frame())
        for _ in range(silent):
            self.send(p.Audio(), silence_frame())

    def barrier(self) -> None:
        """Return once the worker has handled everything sent so far: the reader thread works in
        order, so a speech frame sent now is answered only after the earlier messages."""
        self.send(p.Audio(), speech_frame())
        self.wait_for(lambda m: isinstance(m, p.SpeechStart))

    def wait_for(self, matches: object, *, count: int = 1) -> p.Message:
        deadline = time.monotonic() + WAIT
        found = [m for m, _ in self.seen if matches(m)]  # type: ignore[operator]
        while len(found) < count:
            if time.monotonic() > deadline:
                raise AssertionError(f"timed out; saw {[m.type for m, _ in self.seen]}")
            body = p.read_body(self._inbox)
            assert body is not None, "the worker ended"
            message, payload = p.decode_from_worker(body)
            self.seen.append((message, payload))
            if matches(message):  # type: ignore[operator]
                found.append(message)
        return found[count - 1]

    def of(self, kind: type[p.Message]) -> list[p.Message]:
        return [m for m, _ in self.seen if isinstance(m, kind)]

    def close(self) -> None:
        self.send(p.Shutdown())
        self._thread.join(WAIT)
        for end in (self._outbox, self._source, self._inbox):  # every pipe end, or pytest warns
            end.close()


@contextmanager
def worker(tts: FakeTts, stt: FakeStt | None = None) -> Iterator[LiveWorker]:
    live = LiveWorker(tts, stt or FakeStt())
    try:
        yield live
    finally:
        live.close()


def test_cancelling_everything_stops_the_running_synthesis_and_skips_the_queued_one() -> None:
    hold = threading.Event()
    tts = FakeTts(hold=hold)
    with worker(tts) as live:
        live.send(p.Synthesize(id=1, text="one two three four"))
        live.send(p.Synthesize(id=2, text="five six"))
        assert tts.started.wait(WAIT)
        live.send(p.Cancel())
        live.barrier()
        hold.set()
        live.wait_for(lambda m: isinstance(m, p.SynthDone), count=2)
    done = {m.id: m for m in live.of(p.SynthDone) if isinstance(m, p.SynthDone)}
    assert done[1].cancelled
    assert done[2].cancelled
    assert done[2].audio_ms == 0
    assert len([m for m in live.of(p.AudioOut) if isinstance(m, p.AudioOut) and m.id == 1]) <= 2
    assert tts.stopped == ["one two three four"]
    assert tts.spoken == []


def test_cancelling_one_request_leaves_the_others() -> None:
    hold = threading.Event()
    tts = FakeTts(hold=hold)
    with worker(tts) as live:
        live.send(p.Synthesize(id=1, text="one two three"))
        live.send(p.Synthesize(id=2, text="five six"))
        assert tts.started.wait(WAIT)
        live.send(p.Cancel(id=1))
        live.barrier()
        hold.set()
        live.wait_for(lambda m: isinstance(m, p.SynthDone), count=2)
    done = {m.id: m for m in live.of(p.SynthDone) if isinstance(m, p.SynthDone)}
    assert (done[1].cancelled, done[2].cancelled) == (True, False)
    assert tts.spoken == ["five six"]


def test_a_cancel_for_a_finished_or_unknown_request_does_nothing() -> None:
    tts = FakeTts()
    with worker(tts) as live:
        live.send(p.Cancel(id=99))
        live.send(p.Synthesize(id=1, text="hello there"))
        live.wait_for(lambda m: isinstance(m, p.SynthDone))
        live.send(p.Cancel(id=1))
        live.send(p.Synthesize(id=2, text="again"))
        live.wait_for(lambda m: isinstance(m, p.SynthDone), count=2)
    assert [m.cancelled for m in live.of(p.SynthDone) if isinstance(m, p.SynthDone)] == [
        False,
        False,
    ]


def test_the_worker_hears_speech_and_transcribes_it_while_it_is_still_speaking() -> None:
    hold = threading.Event()
    tts = FakeTts(hold=hold)
    stt = FakeStt(["wait a moment"])
    with worker(tts, stt) as live:
        live.send(p.Synthesize(id=1, text="a long reply here"))
        assert tts.started.wait(WAIT)  # the speaker thread is busy and held
        live.say(voiced=4, silent=7)
        live.wait_for(lambda m: isinstance(m, p.SpeechConfirmed))
        transcript = live.wait_for(lambda m: isinstance(m, p.Transcript))
        assert isinstance(transcript, p.Transcript)
        assert transcript.text == "wait a moment"
        assert not live.of(p.SynthDone)  # the reply is still being spoken
        hold.set()
        live.wait_for(lambda m: isinstance(m, p.SynthDone))


def test_a_cough_is_heard_as_speech_but_never_confirmed() -> None:
    with worker(FakeTts(), FakeStt(["unused"])) as live:
        live.say(voiced=2, silent=7)  # 64 ms: below the 96 ms confirmation
        live.wait_for(lambda m: isinstance(m, (p.TurnDiscarded, p.Transcript)))
    assert live.of(p.SpeechStart)
    assert not live.of(p.SpeechConfirmed)


def test_shutdown_ends_the_worker_with_code_zero() -> None:
    tts = FakeTts()
    live = LiveWorker(tts, FakeStt())
    live.close()
    assert live.exit_code == 0


class Exploding(FakeTts):
    """A speech engine that fails in a way the worker does not expect (not a RuntimeError)."""

    def synthesize(self, text: str, on_audio: Callable[[bytes], bool]) -> None:
        raise KeyError("unknown speaker")


def test_an_unexpected_engine_failure_ends_the_worker_so_the_call_is_not_left_waiting() -> None:
    worker = LiveWorker(Exploding(), FakeStt([]))
    try:
        worker.send(p.Synthesize(id=1, text="Hello there."))
        failure = worker.wait_for(lambda m: isinstance(m, p.WorkerError))
        assert isinstance(failure, p.WorkerError)
        assert failure.code == "thread_failed"
        assert failure.message == "KeyError"  # the type only: no text that could hold patient data
        assert worker.exited.wait(WAIT)  # the hook runs after the error is sent, so wait for it
        assert worker.exited_with == [3]
    finally:
        worker.close()


def queued_after(*messages: p.Message) -> list[bool]:
    """Serve these messages with no speaker thread, so what was queued stays queued, and say for
    each queued reply whether the worker now counts it as cancelled."""
    source = io.BytesIO(b"".join(p.encode(m) for m in messages))
    loop = WorkerLoop(
        source, io.BytesIO(), vad=FakeVad(), stt=FakeStt(), tts=FakeTts(), turns=TURNS,
        clock=time.perf_counter,
    )  # fmt: skip
    loop._serve()
    queued = []
    while not loop._to_say.empty():
        item = loop._to_say.get_nowait()
        assert item is not None
        queued.append(loop._is_cancelled(item))
    return queued


def test_shutdown_drops_the_replies_still_queued_but_end_of_input_finishes_them() -> None:
    replies = [p.Synthesize(id=1, text="First reply here."), p.Synthesize(id=2, text="Second.")]
    assert queued_after(*replies, p.Shutdown()) == [True, True]  # told to stop: not worth saying
    assert queued_after(*replies) == [False, False]  # the stream just ended: finish what was asked
