"""Voice-layer errors: one hierarchy, a stable string code on each (engineering rules)."""

from __future__ import annotations

# The worker exits with this code when the speech models are not on disk; the server reads it.
EXIT_MODELS_MISSING = 3
# ... and with this one when the pronunciation library (espeak-ng) cannot be loaded.
EXIT_ESPEAK_UNAVAILABLE = 4


class VoiceError(Exception):
    """Base of every voice error; `code` is stable and safe to show or log."""

    code = "voice_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ProtocolError(VoiceError):
    """A frame or message broke the worker protocol (A-33)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class WorkerUnavailable(VoiceError):
    """The speech worker did not start, did not answer, or exited (R-161)."""

    code = "worker_unavailable"


class CallSetupFailed(VoiceError):
    """The agent for a new call could not be built (for example the API is unreachable)."""

    code = "call_setup_failed"
