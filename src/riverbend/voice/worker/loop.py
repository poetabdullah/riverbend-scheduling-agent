"""The worker's message loop: protocol frames in, speech events and audio out (A-33, A-43, R-201).

Three threads, so the worker keeps hearing the microphone while it speaks:
- the reader (the caller's thread) reads frames, runs voice detection and turn detection on each
  microphone frame, and queues work;
- the recogniser thread turns a finished utterance into a transcript;
- the speaker thread synthesizes replies one request at a time, checking between pieces of audio
  whether the request was cancelled.
The engines are injected; this file holds no model code. Every write to the sink is under a lock.
"""

from __future__ import annotations

import os
import queue
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import IO, Final

from riverbend.voice import protocol as p
from riverbend.voice.errors import ProtocolError
from riverbend.voice.turns import (
    BYTES_PER_SAMPLE,
    FRAME_SAMPLES,
    SpeechConfirmed,
    SpeechStarted,
    TurnConfig,
    TurnDetector,
    TurnDropped,
    TurnEnded,
    TurnEvent,
)
from riverbend.voice.worker.engines import Stt, Tts, Vad, time_ms

_FRAME_BYTES: Final = FRAME_SAMPLES * BYTES_PER_SAMPLE
_MAX_CHUNK_BYTES: Final = 256 * 1024
_JOIN_SECONDS: Final = 30.0
# A frame the worker cannot parse is reported and skipped when the stream is still in step.
_RECOVERABLE: Final = {"bad_header", "unknown_type", "unexpected_payload"}


@dataclass(frozen=True)
class _Say:
    request: int
    text: str
    generation: int  # a cancel of everything raises the generation; older requests are skipped


@dataclass(frozen=True)
class _Heard:
    audio: bytes
    audio_ms: int


class WorkerLoop:
    def __init__(
        self,
        source: IO[bytes],
        sink: IO[bytes],
        *,
        vad: Vad,
        stt: Stt,
        tts: Tts,
        turns: TurnConfig,
        clock: Callable[[], float],
        exit_process: Callable[[int], None] = os._exit,
    ) -> None:
        self._exit_process = exit_process
        self._source, self._sink = source, sink
        self._vad, self._stt, self._tts = vad, stt, tts
        self._detector = TurnDetector(turns)
        self._clock = clock
        self._pending = b""
        self._turn_id = 0
        self._write_lock = threading.Lock()
        self._cancel_lock = threading.Lock()
        self._generation = 0
        self._cancelled: set[int] = set()
        self._to_recognise: queue.Queue[_Heard | None] = queue.Queue()
        self._to_say: queue.Queue[_Say | None] = queue.Queue()

    def run(self) -> int:
        """Serve until `shutdown` or the end of the stream. Returns a process exit code."""
        if not self._handshake():
            return 2
        workers = [
            threading.Thread(target=self._guarded, args=(self._recognise_forever,), daemon=True),
            threading.Thread(target=self._guarded, args=(self._say_forever,), daemon=True),
        ]
        for worker in workers:
            worker.start()
        try:
            return self._serve()
        finally:
            self._to_recognise.put(None)  # queued work is finished first, then the thread ends
            self._to_say.put(None)
            for worker in workers:
                worker.join(_JOIN_SECONDS)

    def _serve(self) -> int:
        try:
            while True:
                body = p.read_body(self._source)
                if body is None:
                    return 0
                try:
                    message, payload = p.decode_for_worker(body)
                except ProtocolError as problem:
                    self._send(p.WorkerError(code=problem.code, message=problem.message))
                    if problem.code in _RECOVERABLE:
                        continue
                    return 2
                if isinstance(message, p.Shutdown):
                    self._cancel(None)  # told to stop: queued replies are not worth finishing
                    return 0
                self._dispatch(message, payload)
        except ProtocolError as problem:  # a broken stream: say why, then stop
            self._send(p.WorkerError(code=problem.code, message=problem.message))
            return 2

    def _handshake(self) -> bool:
        try:
            body = p.read_body(self._source)
            if body is None:
                return False
            message, _ = p.decode_for_worker(body)
            if not isinstance(message, p.Hello):
                raise ProtocolError("bad_header", "the first message must be hello")
            p.check_version(message.version)
        except ProtocolError as problem:
            self._send(p.WorkerError(code=problem.code, message=problem.message))
            return False
        self._send(
            p.Ready(
                version=p.PROTOCOL_VERSION,
                stt=self._stt.name,
                tts=self._tts.name,
                tts_sample_rate=self._tts.sample_rate,
            )
        )
        return True

    def _dispatch(self, message: p.Message, payload: bytes) -> None:
        match message:
            case p.Audio():
                self._hear(payload)
            case p.SetMode(mode=mode):
                self._pending = b""
                self._vad.reset()
                self._detector.set_mode(mode)
            case p.Ptt(state="down"):
                self._emit(self._detector.press())
            case p.Ptt(state="up"):
                self._emit(self._detector.release())
            case p.Reset():
                self._pending = b""
                self._vad.reset()
                self._detector.reset()
            case p.Synthesize(id=request, text=text):
                with self._cancel_lock:
                    generation = self._generation
                self._to_say.put(_Say(request, text, generation))
            case p.Cancel(id=target):
                self._cancel(target)
            case _:  # a valid message that makes no sense here (for example a second hello)
                self._send(p.WorkerError(code="unexpected_message", message=message.type))

    def _cancel(self, target: int | None) -> None:
        """Stop one request, or all of them. A queued request is skipped, a running one stops
        at its next piece of audio; either way its `synth_done` says it was cancelled."""
        with self._cancel_lock:
            if target is None:
                self._generation += 1
            else:
                self._cancelled.add(target)

    def _is_cancelled(self, say: _Say) -> bool:
        with self._cancel_lock:
            return say.generation != self._generation or say.request in self._cancelled

    def _hear(self, payload: bytes) -> None:
        data = self._pending + payload
        usable = len(data) - len(data) % _FRAME_BYTES
        for start in range(0, usable, _FRAME_BYTES):
            frame = data[start : start + _FRAME_BYTES]
            speech = self._vad.is_speech(frame) if self._detector.mode == "auto" else False
            self._emit(self._detector.feed(frame, speech))
        self._pending = data[usable:]

    def _emit(self, events: list[TurnEvent]) -> None:
        for event in events:
            match event:
                case SpeechStarted():
                    self._send(p.SpeechStart())
                case SpeechConfirmed(voiced_ms=voiced):
                    self._send(p.SpeechConfirmed(voiced_ms=voiced))
                case TurnDropped(reason=reason):
                    self._send(p.TurnDiscarded(reason=reason))
                case TurnEnded(audio=audio, audio_ms=audio_ms):
                    self._to_recognise.put(_Heard(audio, audio_ms))

    def _guarded(self, work: Callable[[], None]) -> None:
        """Run a thread body. An engine failure it does not handle (the expected ones are reported
        per request below) would end this thread alone and leave the call waiting for ever, so the
        whole worker is ended instead and the supervisor restarts it once (R-162)."""
        try:
            work()
        except Exception as problem:  # noqa: BLE001 - reported with its type, then the worker exits
            self._send(p.WorkerError(code="thread_failed", message=type(problem).__name__))
            self._exit_process(3)

    # ----- the recogniser thread -----------------------------------------------------------
    def _recognise_forever(self) -> None:
        while (heard := self._to_recognise.get()) is not None:
            self._transcribe(heard)

    def _transcribe(self, heard: _Heard) -> None:
        started = self._clock()
        try:
            text = self._stt.transcribe(heard.audio)
        except (RuntimeError, ValueError) as problem:
            self._send(p.WorkerError(code="stt_failed", message=str(problem)))
            return
        self._turn_id += 1
        self._send(
            p.Transcript(
                turn_id=self._turn_id,
                text=text,
                audio_ms=heard.audio_ms,
                stt_ms=time_ms(started, self._clock()),
                confidence=round(self._stt.confidence, 3),
            )
        )

    # ----- the speaker thread ---------------------------------------------------------------
    def _say_forever(self) -> None:
        while (say := self._to_say.get()) is not None:
            self._speak(say)

    def _speak(self, say: _Say) -> None:
        started = self._clock()
        if self._is_cancelled(say):
            self._finish_speaking(say, started, first=0, samples=0, cancelled=True)
            return
        first: list[int] = []
        samples = 0

        def deliver(pcm: bytes) -> bool:
            """Send a piece of audio; False tells the engine to stop (the request was cancelled)."""
            nonlocal samples
            if self._is_cancelled(say):
                return False
            if not first:
                first.append(time_ms(started, self._clock()))
            samples += len(pcm) // BYTES_PER_SAMPLE
            for start in range(0, len(pcm), _MAX_CHUNK_BYTES):
                self._send(p.AudioOut(id=say.request), pcm[start : start + _MAX_CHUNK_BYTES])
            return True

        try:
            self._tts.synthesize(say.text, deliver)
        except (RuntimeError, ValueError) as problem:
            self._send(p.WorkerError(code="tts_failed", message=str(problem), id=say.request))
            return
        self._finish_speaking(
            say,
            started,
            first=first[0] if first else 0,
            samples=samples,
            cancelled=self._is_cancelled(say),
        )

    def _finish_speaking(
        self, say: _Say, started: float, *, first: int, samples: int, cancelled: bool
    ) -> None:
        with self._cancel_lock:
            self._cancelled.discard(say.request)
        self._send(
            p.SynthDone(
                id=say.request,
                first_audio_ms=first,
                total_ms=time_ms(started, self._clock()),
                audio_ms=samples * 1000 // self._tts.sample_rate,
                cancelled=cancelled,
            )
        )

    def _send(self, message: p.Message, payload: bytes = b"") -> None:
        frame = p.encode(message, payload)
        with self._write_lock:
            self._sink.write(frame)
            self._sink.flush()
