"""What an interruption means, decided from plain data (A-43, R-194 to R-200).

Pure logic: words and numbers in, a verdict out. The session (`session.py`) does the I/O. The rules
follow what the current voice frameworks document: speech must last a minimum time to count
(LiveKit's minimum interruption duration, here 300 ms in `turns.py`); a backchannel such as
"mm-hmm" or "okay" is told apart from a real interruption by an exact phrase match that applies
only while the assistant is speaking (NVIDIA's NeMo voice agent); and the history keeps only what
was actually heard (OpenAI's Realtime truncate, Pipecat's spoken-text context).
"""

from __future__ import annotations

import difflib
import enum
import re
from dataclasses import dataclass, field
from typing import Final

# Heard while the assistant speaks, these mean "go on", not "stop". "yes" and "no" are missing on
# purpose: they answer a question, and an interrupted read-back must not treat them as filler.
BACKCHANNELS: Final = frozenset(
    {
        "mm", "mm hmm", "mhm", "mmhmm", "uh huh", "uh-huh", "hmm", "okay", "ok", "yeah", "yep",
        "right", "sure", "i see", "got it", "alright", "all right", "go on", "go ahead",
        "oh", "ah", "wow", "great", "good", "fine",
    }
)  # fmt: skip
MAX_BACKCHANNEL_WORDS: Final = 3
# An echo lasts as long as the assistant speaks, so its transcript is long; a short phrase is a
# patient answering by quoting an option the assistant just offered ("Wednesday at one o'clock").
ECHO_MIN_WORDS: Final = 6
ECHO_MATCH: Final = 0.8  # the share of the heard words found, in order, in what the assistant said
PLAYED_TOLERANCE_MS: Final = 150  # a sentence played to within this of its end counts as heard
FINAL_SENTENCE_HEARD: Final = 0.6  # the closing question of a read-back is not a detail

# Fixed lines: no model call, so they are the same every time and can be tested.
REPEAT_READ_BACK: Final = "Sorry, let me say that again. "
OFFER_CODE_AGAIN: Final = (
    "Sorry, I was cut off before you heard your confirmation code. Shall I say it again?"
)
REPEAT_CODE: Final = "Here is your confirmation code again. "
OFFER_CHANGE: Final = " If you want to change that, just tell me."
REPEAT_SAFETY: Final = "Let me say that again. "

# Every line the voice layer says itself after an interruption; the pronunciation checks read them.
FIXED_LINES: Final = tuple(
    line.strip()
    for line in (REPEAT_READ_BACK, OFFER_CODE_AGAIN, REPEAT_CODE, OFFER_CHANGE, REPEAT_SAFETY)
)

CURLY_APOSTROPHE: Final = chr(0x2019)
_NON_WORD = re.compile(r"[^a-z0-9' ]+")
_ASKS_FOR_REPEAT = re.compile(r"\b(repeat|again|say that|what was|pardon|sorry)\b")


class ReplyKind(enum.StrEnum):
    """What the assistant is saying, which decides what an interruption means (R-195 to R-199)."""

    PLAIN = "plain"
    READ_BACK = "read_back"
    CODE = "code"
    SAFETY = "safety"
    GOODBYE = "goodbye"


def classify_reply(*, safety: bool, goodbye: bool, has_pending: bool, has_code: bool) -> ReplyKind:
    """The most protected kind wins: an emergency line, then a goodbye, a read-back, a code."""
    if safety:
        return ReplyKind.SAFETY
    if goodbye:
        return ReplyKind.GOODBYE
    if has_pending:
        return ReplyKind.READ_BACK
    if has_code:
        return ReplyKind.CODE
    return ReplyKind.PLAIN


def normalise(text: str) -> str:
    return " ".join(_NON_WORD.sub(" ", text.casefold().replace(CURLY_APOSTROPHE, "'")).split())


def is_noise(text: str) -> bool:
    """Nothing a person said: empty, or no letters at all."""
    return not any(char.isalpha() for char in text)


def is_backchannel(text: str) -> bool:
    """A short acknowledgement made only of backchannel phrases ("mm-hmm", "yeah okay")."""
    words = normalise(text).split()
    if not words or len(words) > MAX_BACKCHANNEL_WORDS:
        return False
    joined = " ".join(words)
    if joined in BACKCHANNELS:
        return True
    return all(word in BACKCHANNELS for word in words)


def looks_like_echo(heard: str, spoken: str) -> bool:
    """True if `heard` is mostly the assistant's own words, picked up by the microphone."""
    heard_words, spoken_words = normalise(heard).split(), normalise(spoken).split()
    if len(heard_words) < ECHO_MIN_WORDS or not spoken_words:
        return False
    matcher = difflib.SequenceMatcher(None, heard_words, spoken_words, autojunk=False)
    matched = sum(block.size for block in matcher.get_matching_blocks())
    return matched / len(heard_words) >= ECHO_MATCH


# While the assistant speaks, and for a moment after, the microphone hears the room and the
# assistant's own voice: a transcript this short, or mostly the assistant's own words, is not the
# patient. An emergency wording is never ignored, whatever its length.
MIN_WORDS_OVER_ASSISTANT: Final = 3
OVERLAP_SHARE: Final = 0.6  # the share of heard words that are words the assistant is saying
ECHO_GUARD_SECONDS: Final = 0.5


def overlaps_assistant(heard: str, spoken: str) -> bool:
    """Three words or more, most of them among the assistant's own current words."""
    heard_words, spoken_words = normalise(heard).split(), set(normalise(spoken).split())
    if len(heard_words) < MIN_WORDS_OVER_ASSISTANT or not spoken_words:
        return False
    return sum(word in spoken_words for word in heard_words) / len(heard_words) >= OVERLAP_SHARE


def not_the_patient(heard: str, spoken: str) -> bool:
    """Too short to be an answer over the assistant's voice, or the assistant's own words."""
    return len(normalise(heard).split()) < MIN_WORDS_OVER_ASSISTANT or overlaps_assistant(
        heard, spoken
    )


def asks_for_repeat(text: str) -> bool:
    return _ASKS_FOR_REPEAT.search(normalise(text)) is not None


@dataclass
class Segment:
    """One sentence of a reply: sent as one synthesis request, played as one piece of audio."""

    id: int
    written: str
    has_code: bool
    audio_ms: int | None = None  # known once the worker has finished synthesizing it
    played_ms: int = 0  # what the browser says has played
    cancelled: bool = False

    @property
    def fully_played(self) -> bool:
        return self.audio_ms is not None and self.played_ms >= self.audio_ms - PLAYED_TOLERANCE_MS

    @property
    def share_played(self) -> float:
        if not self.audio_ms:
            return 0.0
        return min(1.0, self.played_ms / self.audio_ms)


@dataclass
class Playback:
    """What the patient has been played of the reply that is current, sentence by sentence."""

    segments: list[Segment] = field(default_factory=list)
    frozen: bool = False  # the patient began to speak: audio played since then does not count

    def freeze(self) -> None:
        self.frozen = True

    def unfreeze(self) -> None:
        self.frozen = False

    def drained(self) -> None:
        """The reply played to its natural end: every sentence that was synthesized was heard,
        unless the patient talked over it (then only what had played when they began counts)."""
        if self.frozen:
            return
        for segment in self.segments:
            if not segment.cancelled and segment.audio_ms is not None:
                segment.played_ms = segment.audio_ms

    def add(self, request: int, written: str, *, has_code: bool) -> None:
        self.segments.append(Segment(request, written, has_code))

    def finished(self, request: int, audio_ms: int, *, cancelled: bool) -> None:
        if segment := self._find(request):
            segment.audio_ms, segment.cancelled = audio_ms, cancelled

    def progress(self, request: int, played_ms: int) -> None:
        if self.frozen:
            return
        if segment := self._find(request):
            segment.played_ms = max(segment.played_ms, played_ms)

    def heard_text(self) -> str:
        """The written sentences played in full, from the start, up to the first that was not."""
        heard: list[str] = []
        for segment in self.segments:
            if not segment.fully_played:
                break
            heard.append(segment.written)
        return " ".join(heard)

    def read_back_heard(self) -> bool:
        """Every sentence but the last was played in full, and most of the last (its question)."""
        if not self.segments:
            return False
        *details, last = self.segments
        return all(s.fully_played for s in details) and last.share_played >= FINAL_SENTENCE_HEARD

    def code_text(self) -> str:
        return " ".join(s.written for s in self.segments if s.has_code)

    def code_heard(self) -> bool:
        coded = [s for s in self.segments if s.has_code]
        return bool(coded) and all(s.fully_played for s in coded)

    def spoken_text(self) -> str:
        return " ".join(s.written for s in self.segments)

    def _find(self, request: int) -> Segment | None:
        return next((s for s in self.segments if s.id == request), None)
