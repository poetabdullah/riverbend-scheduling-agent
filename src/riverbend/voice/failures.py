"""What the patient is told when speech fails (A-51, R-230 to R-234).

Every line is fixed text: an engine's own message never reaches the page, because it can name
files, models or library internals. The code of a worker error decides which line applies.
"""

from __future__ import annotations

RECOGNITION_FAILED = "That could not be made out. Please say it again."
SYNTHESIS_FAILED = "That reply could not be spoken. Its written text is on the page."
SYNTHESIS_FAILED_WITH_CODE = (
    "That reply could not be spoken, so your confirmation code was not read out. "
    "The code is written on the page."
)
SPEECH_PROBLEM = "The speech system had a problem. The call is still open."
AGENT_FAILED = "Something went wrong on our side. Please call again."


def worker_error_notice(code: str, *, has_code: bool = False) -> str:
    """The notice for a worker error code. An unrecognised code gets the general line."""
    if code == "stt_failed":
        return RECOGNITION_FAILED
    if code == "tts_failed":
        return SYNTHESIS_FAILED_WITH_CODE if has_code else SYNTHESIS_FAILED
    return SPEECH_PROBLEM


SETUP_FAILED = "The assistant could not be started. Please try again."
