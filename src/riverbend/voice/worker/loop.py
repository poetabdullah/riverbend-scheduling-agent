"""The worker's message loop: protocol frames in, speech events and audio out (A-33, R-165).

Single-threaded on purpose: the skeleton is half-duplex, so nothing needs to be heard while a
reply is being synthesized. The engines are injected; this file holds no model code.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import IO, Final

from riverbend.voice import protocol as p
from riverbend.voice.errors import ProtocolError
from riverbend.voice.turns import (
    BYTES_PER_SAMPLE,
    FRAME_SAMPLES,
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
# A frame the worker cannot parse is reported and skipped when the stream is still in step.
_RECOVERABLE: Final = {"bad_header", "unknown_type", "unexpected_payload"}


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
    ) -> None:
        self._source, self._sink = source, sink
        self._vad, self._stt, self._tts = vad, stt, tts
        self._detector = TurnDetector(turns)
        self._clock = clock
        self._pending = b""
        self._turn_id = 0
        self._write_lock = threading.Lock()

    def run(self) -> int:
        """Serve until `shutdown` or the end of the stream. Returns a process exit code."""
        try:
            if not self._handshake():
                return 2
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
                    return 0
                self._dispatch(message, payload)
        except ProtocolError as problem:  # a broken stream: say why, then stop
            self._send(p.WorkerError(code=problem.code, message=problem.message))
            return 2

    def _handshake(self) -> bool:
        body = p.read_body(self._source)
        if body is None:
            return False
        try:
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
                self._speak(request, text)
            case _:  # a valid message that makes no sense here (for example a second hello)
                self._send(p.WorkerError(code="unexpected_message", message=message.type))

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
                case TurnDropped(reason=reason):
                    self._send(p.TurnDiscarded(reason=reason))
                case TurnEnded(audio=audio, audio_ms=audio_ms):
                    self._transcribe(audio, audio_ms)

    def _transcribe(self, audio: bytes, audio_ms: int) -> None:
        started = self._clock()
        try:
            text = self._stt.transcribe(audio)
        except (RuntimeError, ValueError) as problem:
            self._send(p.WorkerError(code="stt_failed", message=str(problem)))
            return
        self._turn_id += 1
        self._send(
            p.Transcript(
                turn_id=self._turn_id,
                text=text,
                audio_ms=audio_ms,
                stt_ms=time_ms(started, self._clock()),
            )
        )

    def _speak(self, request: int, text: str) -> None:
        started = self._clock()
        first: list[int] = []
        samples = 0

        def deliver(pcm: bytes) -> None:
            nonlocal samples
            if not first:
                first.append(time_ms(started, self._clock()))
            samples += len(pcm) // BYTES_PER_SAMPLE
            for start in range(0, len(pcm), _MAX_CHUNK_BYTES):
                self._send(p.AudioOut(id=request), pcm[start : start + _MAX_CHUNK_BYTES])

        try:
            self._tts.synthesize(text, deliver)
        except (RuntimeError, ValueError) as problem:
            self._send(p.WorkerError(code="tts_failed", message=str(problem), id=request))
            return
        self._send(
            p.SynthDone(
                id=request,
                first_audio_ms=first[0] if first else 0,
                total_ms=time_ms(started, self._clock()),
                audio_ms=samples * 1000 // self._tts.sample_rate,
            )
        )

    def _send(self, message: p.Message, payload: bytes = b"") -> None:
        frame = p.encode(message, payload)
        with self._write_lock:
            self._sink.write(frame)
            self._sink.flush()
