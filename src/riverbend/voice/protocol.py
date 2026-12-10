"""The speech-worker protocol, version 1 (A-33, R-163). One codec, used by both sides.

A frame is a 4-byte big-endian length N, then N bytes of body. The body is a 2-byte big-endian
header length H, a UTF-8 JSON header of H bytes (its `type` names the message) and an optional
binary payload, the rest of the body. Microphone audio travels to the worker as 16 kHz mono
16-bit little-endian PCM; synthesized audio comes back as 24 kHz mono 16-bit PCM (`ready` states
the rate). Only `audio` and `audio_out` carry a payload.
"""

from __future__ import annotations

import struct
from typing import IO, Annotated, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from riverbend.voice.errors import ProtocolError

PROTOCOL_VERSION: Final = 2  # 2: the worker hears while it speaks; cancel, speech_confirmed
MAX_FRAME_BYTES: Final = 1 << 20
MIC_SAMPLE_RATE: Final = 16_000
MAX_TEXT_CHARS: Final = 2_000
_LENGTH = struct.Struct(">I")
_HEADER_LENGTH = struct.Struct(">H")


class _Message(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


# --- server to worker -------------------------------------------------------------------------
class Hello(_Message):
    type: Literal["hello"] = "hello"
    version: int


class Audio(_Message):
    """Microphone audio; the PCM bytes are the payload."""

    type: Literal["audio"] = "audio"


class SetMode(_Message):
    type: Literal["mode"] = "mode"
    mode: Literal["auto", "ptt"]


class Ptt(_Message):
    type: Literal["ptt"] = "ptt"
    state: Literal["down", "up"]


class Reset(_Message):
    """Forget any half-heard speech (sent when a spoken reply ends)."""

    type: Literal["reset"] = "reset"


class Synthesize(_Message):
    type: Literal["synthesize"] = "synthesize"
    id: int
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)


class Cancel(_Message):
    """Stop synthesizing: request `id`, or every queued and running request when `id` is None."""

    type: Literal["cancel"] = "cancel"
    id: int | None = None


class Shutdown(_Message):
    type: Literal["shutdown"] = "shutdown"


# --- worker to server -------------------------------------------------------------------------
class Ready(_Message):
    type: Literal["ready"] = "ready"
    version: int
    stt: str
    tts: str
    tts_sample_rate: int


class SpeechStart(_Message):
    type: Literal["speech_start"] = "speech_start"


class SpeechConfirmed(_Message):
    """The patient's speech has lasted long enough to count as speech (not a cough or a click)."""

    type: Literal["speech_confirmed"] = "speech_confirmed"
    voiced_ms: int


class Transcript(_Message):
    type: Literal["transcript"] = "transcript"
    turn_id: int
    text: str
    audio_ms: int
    stt_ms: int
    confidence: float = 1.0  # the probability of the least certain word piece (1.0 = unknown)


class TurnDiscarded(_Message):
    type: Literal["turn_discarded"] = "turn_discarded"
    reason: Literal["too_short"]


class AudioOut(_Message):
    """A piece of synthesized speech for request `id`; the PCM bytes are the payload."""

    type: Literal["audio_out"] = "audio_out"
    id: int


class SynthDone(_Message):
    type: Literal["synth_done"] = "synth_done"
    id: int
    first_audio_ms: int
    total_ms: int
    audio_ms: int
    cancelled: bool = False


class WorkerError(_Message):
    type: Literal["error"] = "error"
    code: str
    message: str
    id: int | None = None


ToWorker = Annotated[
    Hello | Audio | SetMode | Ptt | Reset | Synthesize | Cancel | Shutdown,
    Field(discriminator="type"),
]
FromWorker = Annotated[
    Ready
    | SpeechStart
    | SpeechConfirmed
    | Transcript
    | TurnDiscarded
    | AudioOut
    | SynthDone
    | WorkerError,
    Field(discriminator="type"),
]
Message = (
    Hello
    | Audio
    | SetMode
    | Ptt
    | Reset
    | Synthesize
    | Cancel
    | Shutdown
    | Ready
    | SpeechStart
    | SpeechConfirmed
    | Transcript
    | TurnDiscarded
    | AudioOut
    | SynthDone
    | WorkerError
)
_TO_WORKER: TypeAdapter[ToWorker] = TypeAdapter(ToWorker)
_FROM_WORKER: TypeAdapter[FromWorker] = TypeAdapter(FromWorker)
_CARRIES_PAYLOAD = (Audio, AudioOut)


def encode(message: Message, payload: bytes = b"") -> bytes:
    """One frame. A payload is allowed only on the two audio messages."""
    if payload and not isinstance(message, _CARRIES_PAYLOAD):
        raise ProtocolError("unexpected_payload", f"a {message.type} message carries no payload")
    header = message.model_dump_json().encode("utf-8")
    body = _HEADER_LENGTH.pack(len(header)) + header + payload
    if len(body) > MAX_FRAME_BYTES:
        raise ProtocolError("frame_too_large", f"a frame of {len(body)} bytes exceeds the limit")
    return _LENGTH.pack(len(body)) + body


def frame_length(prefix: bytes) -> int:
    """The body length announced by the 4-byte prefix; refuses one over the limit."""
    (length,) = _LENGTH.unpack(prefix)
    if length > MAX_FRAME_BYTES:
        raise ProtocolError("frame_too_large", f"a frame of {length} bytes exceeds the limit")
    return int(length)


def _decode(
    body: bytes, adapter: TypeAdapter[ToWorker] | TypeAdapter[FromWorker]
) -> tuple[Message, bytes]:
    if len(body) < _HEADER_LENGTH.size:
        raise ProtocolError("bad_header", "the frame is too short to hold a header")
    (header_length,) = _HEADER_LENGTH.unpack_from(body)
    end = _HEADER_LENGTH.size + header_length
    if end > len(body):
        raise ProtocolError("bad_header", "the header is longer than the frame")
    try:
        message = adapter.validate_json(body[_HEADER_LENGTH.size : end])
    except ValidationError as problem:
        kinds = {error["type"] for error in problem.errors()}
        code = "unknown_type" if "union_tag_invalid" in kinds else "bad_header"
        raise ProtocolError(code, "the header is not a valid message") from problem
    payload = body[end:]
    if payload and not isinstance(message, _CARRIES_PAYLOAD):
        raise ProtocolError("unexpected_payload", f"a {message.type} message carries no payload")
    return message, payload


def decode_for_worker(body: bytes) -> tuple[Message, bytes]:
    """Decode a frame body the worker received (server to worker messages only)."""
    return _decode(body, _TO_WORKER)


def decode_from_worker(body: bytes) -> tuple[Message, bytes]:
    """Decode a frame body the server received (worker to server messages only)."""
    return _decode(body, _FROM_WORKER)


def read_body(stream: IO[bytes]) -> bytes | None:
    """The next frame body from a blocking stream; None at a clean end of stream."""
    prefix = stream.read(_LENGTH.size)
    if not prefix:
        return None
    if len(prefix) < _LENGTH.size:
        raise ProtocolError("truncated", "the stream ended inside a length prefix")
    body = stream.read(frame_length(prefix))
    if len(body) != frame_length(prefix):
        raise ProtocolError("truncated", "the stream ended inside a frame")
    return body


def check_version(version: int) -> None:
    if version != PROTOCOL_VERSION:
        raise ProtocolError(
            "version_mismatch", f"protocol version {version}, this side speaks {PROTOCOL_VERSION}"
        )
