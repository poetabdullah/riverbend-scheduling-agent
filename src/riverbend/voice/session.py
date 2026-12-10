"""One phone-style call: the browser, the speech worker and the agent core, joined (R-166).

The microphone is always open (R-167). States: LISTENING (waiting for the patient), THINKING (a
transcript arrived and the agent core is working in a thread), SPEAKING (a reply is being
synthesized and played). Speech while SPEAKING or THINKING is an interruption, and what it means
depends on what was playing (A-43, `interruptions.py`):

- 300 ms of speech over a reply lowers the volume in the browser; the transcript then decides:
  a backchannel, noise or the assistant's own echo restores it, anything else stops the reply;
- a read-back not fully heard is dropped, said again, and needs a fresh yes (R-195);
- a confirmation code not fully heard is never counted as delivered (R-196);
- an emergency message is never cut and is said again if talked over (R-198);
- an interrupted goodbye cancels the hang-up (R-199);
- speech while thinking cancels the turn and merges the two utterances, unless a commit is already
  running, which completes whole (R-197);
- if the speech worker dies, it is started once more, the patient is told once, and whatever was in
  flight is dropped or asked again; a second loss ends the call (A-46, R-206 to R-209).
"""

from __future__ import annotations

import asyncio
import enum
import logging
from collections.abc import Awaitable, Callable, Coroutine
from typing import TYPE_CHECKING, Any, Protocol

from riverbend.agent.events import (
    ABUSE_WARNED,
    CALL_CLOSED_BY_PATIENT,
    CALL_ENDED_FOR_ABUSE,
    CALL_ENDED_FOR_SILENCE,
    CODE_NOT_DELIVERED,
    READ_BACK_DROPPED,
    SILENCE_REPROMPTED,
    TURN_FORGOTTEN_ON_RESTART,
    TURN_MERGED,
    UTTERANCE_TOO_LONG,
    VOICE_WORKER_GAVE_UP,
    VOICE_WORKER_RESTARTED,
)
from riverbend.domain.affirmation import is_explicit_affirmation
from riverbend.voice import protocol as p
from riverbend.voice.errors import WorkerUnavailable
from riverbend.voice.interruptions import (
    OFFER_CHANGE,
    OFFER_CODE_AGAIN,
    REPEAT_CODE,
    REPEAT_READ_BACK,
    REPEAT_SAFETY,
    Playback,
    ReplyKind,
    asks_for_repeat,
    classify_reply,
    is_backchannel,
    is_noise,
    looks_like_echo,
)
from riverbend.voice.lifecycle import (
    ABUSE_CLOSING,
    ABUSE_WARNING,
    ASK_AGAIN,
    GOODBYE,
    HANG_UP_AFTER_SECONDS,
    REPROMPT,
    REPROMPT_AFTER_SECONDS,
    SILENCE_GOODBYE,
    TOO_LONG,
    WORKER_GAVE_UP,
    WORKER_RESTARTED,
    Utterance,
    classify,
)
from riverbend.voice.rendering import contains_code, render_for_speech
from riverbend.voice.speech import sentences
from riverbend.voice.supervisor import WorkerProcess
from riverbend.voice.turns import TurnConfig

if TYPE_CHECKING:
    from riverbend.agent.orchestrator import Checkpoint
    from riverbend.agent.state import Pending

MAX_MIC_CHUNK_BYTES = 64 * 1024
MAX_WORKER_RESTARTS = 1  # per call: a second loss ends it, there is no third try (R-207)
ECHO_TAIL_SECONDS = 2.0  # a transcript this soon after a reply that matches it is the reply's echo
logger = logging.getLogger(__name__)


class CallAgent(Protocol):
    """What a call needs from the agent core: the same `handle` the text CLI uses, and the hooks
    that let the voice layer keep the conversation true to what the patient heard (A-43)."""

    @property
    def has_pending(self) -> bool: ...
    @property
    def commits_made(self) -> int: ...
    @property
    def last_reply_was_safety(self) -> bool: ...

    def handle(self, text: str) -> str: ...
    def close(self) -> None: ...
    def interrupt(self) -> Pending | None: ...
    def restate(self, pending: Pending) -> None: ...
    def checkpoint(self) -> Checkpoint: ...
    def rollback(self, checkpoint: Checkpoint) -> None: ...
    def trim_last_reply(self, heard: str) -> None: ...
    def note(self, event: str, **fields: Any) -> None: ...


class Browser(Protocol):
    async def send_json(self, payload: dict[str, Any]) -> None: ...
    async def send_audio(self, pcm: bytes) -> None: ...


class CallState(enum.StrEnum):
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    ENDED = "ended"


class VoiceSession:
    def __init__(
        self,
        worker: WorkerProcess,
        browser: Browser,
        agent: CallAgent,
        greeting: str,
        *,
        silence_ms: int,
        clock: Callable[[], float],
        max_utterance_ms: int = TurnConfig().max_utterance_ms,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._worker, self._browser, self._agent = worker, browser, agent
        self._greeting = greeting
        self._silence_ms = silence_ms
        self._clock = clock
        self._max_utterance_ms = max_utterance_ms
        self._sleep = sleep  # injected by tests, so the silence clock never waits in real time
        self.state = CallState.SPEAKING
        self._mode = "auto"
        self._pending: set[int] = set()
        self.ended = asyncio.Event()
        self._handling: asyncio.Future[str] | None = None
        self._turn: dict[str, int] = {}
        self._first_audio: dict[int, int] = {}
        self._tasks: set[asyncio.Task[None]] = set()
        # what is being said, and what an interruption of it would mean
        self._playback = Playback()
        self._kind = ReplyKind.PLAIN
        self._last_segment: int | None = None
        self._ducked = False
        self._safety_spoken_over = False
        self._safety_repeats = 0
        self._hang_up_after_playback = False
        self._reply_ended_at = -1e9
        self._last_spoken = ""
        # what is held over until the current reply has played
        self._superseded: list[str] = []  # speech while the agent was thinking
        self._held_text = ""
        self._undelivered_code = ""
        self._offered_code_again = False
        self._talked_over = False  # the patient began to speak during the reply now playing
        self._awaiting_duck_report = False
        self._reply_from_agent = False  # False for the lines the voice layer says itself
        # how the call may end without the model (A-39, A-44)
        self._abuse_count = 0
        self._reprompted = False  # asked once if the patient is still there
        self._silence_task: asyncio.Task[None] | None = None
        # the speech worker dying and being started again (A-46)
        self._restarts = 0
        self._worker_up = asyncio.Event()  # cleared while a new worker loads its models
        self._worker_up.set()
        self._lost_while_thinking = False

    # -- browser side --------------------------------------------------------------------------
    async def start(self) -> None:
        ready = self._worker.ready
        assert ready is not None  # the server starts the worker before any call
        await self._browser.send_json(
            {"type": "ready", "sample_rate": ready.tts_sample_rate, "mode": self._mode}
        )
        await self._say(self._greeting, ReplyKind.PLAIN)

    async def on_microphone(self, pcm: bytes) -> None:
        """The microphone is open for the whole call: the worker must hear the patient talk over
        the assistant (R-167)."""
        if self.state is CallState.ENDED or len(pcm) > MAX_MIC_CHUNK_BYTES:
            return
        await self._send(p.Audio(), pcm)

    async def on_control(self, message: dict[str, Any]) -> None:
        if not self._worker_up.is_set() and message.get("type") != "progress":
            return  # a new worker is loading: only what the page heard is still of use
        match message:
            case {"type": "mode", "mode": "auto" | "ptt" as mode} if (
                self.state is CallState.LISTENING
            ):
                self._mode = mode
                await self._send(p.SetMode(mode=mode))
                await self._browser.send_json({"type": "mode", "mode": mode})
            case {"type": "ptt", "state": "down" | "up" as key} if self._mode == "ptt":
                await self._send(p.Ptt(state=key))
            case {"type": "playback_done"} if (
                self.state is CallState.SPEAKING and not self._pending
            ):
                await self._after_playback()
            case {"type": "progress", "segments": list(segments)}:
                self._on_progress(segments)

    # -- worker side ---------------------------------------------------------------------------
    async def pump(self) -> None:
        """Handle worker messages until the call ends. A worker that is lost is started again
        once; the call ends itself if that fails or it happens a second time (R-162)."""
        while self.state is not CallState.ENDED:
            try:
                message, payload = await self._worker.receive()
            except WorkerUnavailable as problem:
                await self._on_worker_lost(problem)
                continue
            await self._on_worker(message, payload)

    def _on_progress(self, segments: list[Any]) -> None:
        """How much of each sentence the page has played. Anything malformed is ignored. The first
        report after a duck freezes the count: audio played under the patient's speech is not
        counted as heard (R-195, R-196)."""
        for entry in segments:
            if isinstance(entry, dict):
                try:
                    self._playback.progress(int(entry["id"]), int(entry["played_ms"]))
                except KeyError, TypeError, ValueError:
                    continue
        if self._awaiting_duck_report:
            self._awaiting_duck_report = False
            self._playback.freeze()

    async def _on_worker(self, message: p.Message, payload: bytes) -> None:
        match message:
            case p.SpeechStart():
                await self._on_speech_start()
            case p.SpeechConfirmed():
                await self._on_speech_confirmed()
            case p.TurnDiscarded():
                await self._on_turn_discarded(message)
            case p.Transcript():
                await self._on_transcript(message)
            case p.AudioOut(id=request) if request in self._pending:
                await self._forward_audio(request, payload)
            case p.SynthDone(id=request) if request in self._pending:
                await self._on_synth_done(message)
            case p.WorkerError():
                await self._on_worker_error(message)

    async def _on_speech_start(self) -> None:
        if self.state is CallState.LISTENING:
            self._disarm_silence()  # they are speaking: not silence (R-178)
        await self._browser.send_json({"type": "speech_start"})
        if self._mode == "ptt":  # the key is held: that is as sure as speech gets
            await self._on_speech_confirmed()

    async def _on_turn_discarded(self, message: p.TurnDiscarded) -> None:
        await self._restore_volume()
        await self._browser.send_json({"type": "ignored", "reason": message.reason})
        if self.state is CallState.LISTENING:
            self._arm_silence()  # a cough is not an answer: the clock starts again

    async def _forward_audio(self, request: int, payload: bytes) -> None:
        if request != self._last_segment:  # the page learns which segment the audio belongs to
            self._last_segment = request
            await self._browser.send_json({"type": "segment", "id": request})
        await self._browser.send_audio(payload)

    # -- interruptions -------------------------------------------------------------------------
    async def _on_speech_confirmed(self) -> None:
        """The patient has spoken for long enough to count (a cough does not get here)."""
        if self.state is not CallState.SPEAKING:
            return
        if self._kind is ReplyKind.SAFETY:  # an emergency message is never cut (R-198)
            self._safety_spoken_over = True
            return
        self._talked_over = True
        if not self._ducked:
            self._ducked = True
            self._awaiting_duck_report = True
            await self._browser.send_json({"type": "duck"})

    async def _restore_volume(self) -> None:
        self._awaiting_duck_report = False
        if self._ducked:
            self._ducked = False
            await self._browser.send_json({"type": "unduck"})

    async def _on_transcript(self, message: p.Transcript) -> None:
        text = message.text.strip()
        if self.state is CallState.SPEAKING:
            await self._transcript_while_speaking(text)
        elif self.state is CallState.THINKING:
            await self._transcript_while_thinking(text)
        elif self.state is CallState.LISTENING:
            await self._transcript_while_listening(text, message)

    async def _transcript_while_listening(self, text: str, message: p.Transcript) -> None:
        if self._talked_over:  # they began to speak while the reply was still playing
            self._talked_over = False
            await self._judge_interruption(text, stop=False)
            return
        if is_noise(text):
            await self._browser.send_json({"type": "ignored", "reason": "nothing_heard"})
            self._arm_silence()
            return
        recent = self._clock() - self._reply_ended_at < ECHO_TAIL_SECONDS
        if recent and looks_like_echo(text, self._last_spoken):
            await self._browser.send_json({"type": "ignored", "reason": "echo"})
            self._arm_silence()
            return
        too_long = message.audio_ms >= self._max_utterance_ms
        if too_long and classify(text) is not Utterance.EMERGENCY:  # an emergency is never dropped
            self._agent.note(UTTERANCE_TOO_LONG)
            await self._browser.send_json({"type": "transcript", "text": text})
            self._forget_pending()
            await self._say(TOO_LONG, ReplyKind.PLAIN)
            return
        self._turn = {
            "endpoint_ms": self._silence_ms if self._mode == "auto" else 0,
            "stt_ms": message.stt_ms,
            "audio_ms": message.audio_ms,
        }
        await self._start_turn(text)

    async def _transcript_while_speaking(self, text: str) -> None:
        if self._kind is ReplyKind.SAFETY:  # said over the emergency message: it is said again
            await self._browser.send_json({"type": "ignored", "reason": "emergency_message"})
            return
        await self._judge_interruption(text, stop=True)

    async def _judge_interruption(self, text: str, *, stop: bool) -> None:
        """Backchannel, noise and echo are false interruptions; anything else is real."""
        if is_noise(text):
            await self._false_interruption("nothing_heard")
        elif is_backchannel(text):
            await self._false_interruption("backchannel")
        elif looks_like_echo(text, self._playback.spoken_text()):
            await self._false_interruption("echo")
        else:
            await self._barge_in(text, stop=stop)

    async def _false_interruption(self, reason: str) -> None:
        self._talked_over = False
        self._playback.unfreeze()
        await self._restore_volume()
        await self._browser.send_json({"type": "ignored", "reason": reason})
        if self.state is CallState.LISTENING:  # the reply had ended: that sound was not an answer
            self._arm_silence()

    async def _barge_in(self, text: str, *, stop: bool = True) -> None:
        """A real interruption: stop, cancel, and decide by what was playing (A-43). With
        `stop` False the reply had already played out; only the policy applies."""
        playback, kind = self._playback, self._kind
        self._talked_over = False
        if stop:
            await self._browser.send_json({"type": "stop"})
            await self._send(p.Cancel())
            self._pending.clear()  # whatever the worker still sends for these is stale
        self._ducked = False
        self._awaiting_duck_report = False
        if self._reply_from_agent:  # a line the voice layer said itself is not in the history
            self._agent.trim_last_reply(playback.heard_text())
        # Whatever the patient said earlier and is still waiting to be answered joins this turn.
        text = " ".join(filter(None, [self._held_text, *self._superseded, text]))
        self._held_text, self._superseded = "", []
        await self._browser.send_json({"type": "transcript", "text": text})
        if kind is ReplyKind.GOODBYE:
            self._hang_up_after_playback = False  # the patient is still here (R-199)
        elif kind is ReplyKind.READ_BACK and not playback.read_back_heard():
            if await self._repeat_read_back(text):
                return
        elif kind is ReplyKind.CODE and not playback.code_heard():
            self._undelivered_code = playback.code_text()
            if is_explicit_affirmation(text) or asks_for_repeat(text):
                await self._repeat_code()
                return
            self._held_text, self._offered_code_again = text, True
            await self._say(OFFER_CODE_AGAIN, ReplyKind.PLAIN)
            return
        await self._start_turn(text)

    async def _repeat_read_back(self, text: str) -> bool:
        """A read-back the patient did not hear in full: whatever they say now is not consent. A
        yes (they thought they knew) gets the read-back again and must be said afresh; any other
        words go to the agent, with nothing pending (R-195). Returns True if it said it again."""
        pending = self._agent.interrupt()
        if pending is None or not is_explicit_affirmation(text, pending.action):
            return False
        self._agent.restate(pending)
        await self._say(REPEAT_READ_BACK + pending.read_back, ReplyKind.READ_BACK)
        return True

    async def _repeat_code(self) -> None:
        code = self._undelivered_code
        self._offered_code_again = False
        await self._say(REPEAT_CODE + code, ReplyKind.CODE)

    async def _transcript_while_thinking(self, text: str) -> None:
        """The patient spoke while the agent was working: both utterances become one turn, unless
        a change was already committed, which stands (R-197). Nothing can stop the thread, so
        this waits for it in `_respond`."""
        if is_noise(text) or is_backchannel(text):
            reason = "nothing_heard" if is_noise(text) else "backchannel"
            await self._browser.send_json({"type": "ignored", "reason": reason})
            return
        self._superseded.append(text)
        await self._browser.send_json({"type": "transcript", "text": text})

    # -- turns ---------------------------------------------------------------------------------
    async def _start_turn(self, text: str) -> None:
        self._reprompted = False  # they spoke: a later silence is reprompted again (A-44)
        if self._offered_code_again:  # they were asked whether to say the code again
            self._offered_code_again = False
            if is_explicit_affirmation(text) or asks_for_repeat(text):
                await self._repeat_code()
                return
            text = f"{self._held_text} {text}".strip()
            self._held_text = ""
        if await self._without_the_model(text):
            return
        self.state = CallState.THINKING
        await self._browser.send_json({"type": "state", "state": "thinking"})
        await self._browser.send_json({"type": "transcript", "text": text})
        self._spawn(self._respond(text))

    def _forget_pending(self) -> None:
        """A line only the voice layer says is about to change the subject. A yes to it must not
        count as a yes to a read-back that is still waiting (R-28, R-31)."""
        if self._agent.interrupt() is not None:
            self._agent.note(READ_BACK_DROPPED)

    async def _without_the_model(self, text: str) -> bool:
        """A goodbye or abusive language is answered with a fixed line and no model call, and an
        emergency or self-harm wording is left to the agent's safety check (A-39, A-44). True if
        this turn was handled here."""
        kind = classify(text)
        closing = kind is Utterance.CLOSING and not self._agent.has_pending
        if kind is not Utterance.ABUSE and not closing:
            return False
        await self._browser.send_json({"type": "transcript", "text": text})
        if closing:
            self._agent.note(CALL_CLOSED_BY_PATIENT)
            await self.say_goodbye_and_hang_up(GOODBYE)
        elif self._abuse_count == 0:
            self._abuse_count = 1
            self._agent.note(ABUSE_WARNED)
            self._forget_pending()
            await self._say(ABUSE_WARNING, ReplyKind.PLAIN)
        else:
            self._agent.note(CALL_ENDED_FOR_ABUSE)
            await self.say_goodbye_and_hang_up(ABUSE_CLOSING)
        return True

    async def _respond(self, text: str) -> None:
        started = self._clock()
        offer = ""
        self._lost_while_thinking = False
        while True:
            checkpoint, commits = self._agent.checkpoint(), self._agent.commits_made
            # The thread cannot be interrupted, so a hang-up must not cancel the wait on it: `end`
            # closes the agent only once `handle` has finished (see `_close_agent_when_idle`).
            self._handling = asyncio.ensure_future(asyncio.to_thread(self._agent.handle, text))
            try:
                reply = await asyncio.shield(self._handling)
            except Exception as problem:  # noqa: BLE001 - reported to the caller, logged by type
                logger.error("the agent failed on a spoken turn: %s", type(problem).__name__)
                await self.end("Something went wrong on our side. Please call again.")
                return
            if not self._superseded:
                break
            extra, self._superseded = " ".join(self._superseded), []
            if self._agent.commits_made > commits:  # it ran: tell the result, answer them next
                self._held_text, offer = extra, OFFER_CHANGE
                break
            if classify(extra) in (Utterance.ABUSE, Utterance.CLOSING):  # not for the model (A-44)
                self._held_text = extra  # this turn's answer plays first, then the gate decides
                break
            self._agent.rollback(checkpoint)  # nothing was committed: forget the cancelled turn
            self._agent.note(TURN_MERGED)
            text = f"{text} {extra}"
        await self._worker_up.wait()  # a new worker is loading: nothing can be said until it is up
        if self._lost_while_thinking:
            self._lost_while_thinking = False
            if self._agent.commits_made == commits:  # nothing was committed: forget the turn (A-46)
                self._agent.rollback(checkpoint)
                self._agent.note(TURN_FORGOTTEN_ON_RESTART)
                await self._say_after_restart()
                return
            reply = f"{WORKER_RESTARTED} {reply}"  # a commit ran: its result must still be told
        self._turn["agent_ms"] = round((self._clock() - started) * 1000)
        reply += offer
        kind = classify_reply(
            safety=self._agent.last_reply_was_safety,
            goodbye=False,
            has_pending=self._agent.has_pending,
            has_code=contains_code(reply),
        )
        # No await between the check for speech while thinking and registering this reply, so a
        # transcript that arrives next is judged against the reply and not against a gap.
        pieces = self._begin_reply(reply, kind, from_agent=True)
        await self._browser.send_json({"type": "reply", "text": reply})
        await self._send_reply(pieces)

    async def _say(self, text: str, kind: ReplyKind, *, repeat: bool = False) -> None:
        """Say a line the voice layer makes itself (a greeting, an offer, a repeat)."""
        await self._send_reply(self._begin_reply(text, kind, repeat=repeat, from_agent=False))

    def _begin_reply(
        self, text: str, kind: ReplyKind, *, repeat: bool = False, from_agent: bool
    ) -> list[tuple[int, str]]:
        """Take the SPEAKING state and register every piece, with no await, so the call cannot
        look finished while later pieces are still to be queued. The page keeps the written
        reply; the audio is rendered, one request per sentence so playback progress maps back."""
        self._disarm_silence()
        self.state = CallState.SPEAKING
        self._kind = kind
        self._playback = Playback()
        self._last_segment = None
        self._talked_over = False
        self._awaiting_duck_report = False
        self._reply_from_agent = from_agent
        self._last_spoken = text
        if kind is ReplyKind.SAFETY and not repeat:
            self._safety_repeats, self._safety_spoken_over = 1, False
        pieces: list[tuple[int, str]] = []
        for written in sentences(text) or [text]:
            rendered = render_for_speech(written)
            for number, piece in enumerate(sentences(rendered) or [rendered]):
                request = self._worker.next_request_id()
                self._playback.add(
                    request, written if number == 0 else "", has_code=contains_code(written)
                )
                pieces.append((request, piece))
        self._pending.update(request for request, _ in pieces)
        return pieces

    async def _send_reply(self, pieces: list[tuple[int, str]]) -> None:
        await self._restore_volume()  # a reply never starts quietly because the last was ducked
        await self._browser.send_json({"type": "state", "state": "speaking"})
        for request, piece in pieces:
            if request not in self._pending:  # cancelled, or the worker was lost, meanwhile
                break
            await self._send(p.Synthesize(id=request, text=piece))

    async def _on_synth_done(self, message: p.SynthDone) -> None:
        self._pending.discard(message.id)
        self._playback.finished(message.id, message.audio_ms, cancelled=message.cancelled)
        self._first_audio.setdefault(message.id, message.first_audio_ms)
        if self._pending:
            return
        if self._turn:
            first = self._first_audio.get(min(self._first_audio), 0)
            self._turn["tts_first_ms"] = first
            self._turn["first_answer_audio_ms"] = sum(
                self._turn.get(key, 0)
                for key in ("endpoint_ms", "stt_ms", "agent_ms", "tts_first_ms")
            )
            await self._browser.send_json({"type": "metrics", **self._turn})
            self._turn, self._first_audio = {}, {}
        await self._browser.send_json({"type": "reply_done"})

    async def _after_playback(self) -> None:
        """The reply has played to its end: say what is owed, hang up, or listen."""
        self._reply_ended_at = self._clock()
        self._playback.drained()
        await self._restore_volume()
        if self._kind is ReplyKind.CODE and self._playback.code_heard():
            self._undelivered_code = ""  # only now is the code delivered (R-196)
        if self._kind is ReplyKind.SAFETY and self._safety_spoken_over and self._safety_repeats > 0:
            self._safety_repeats -= 1  # said again once, never in a loop (R-198)
            self._safety_spoken_over = False
            await self._say(REPEAT_SAFETY + self._last_spoken, ReplyKind.SAFETY, repeat=True)
            return
        self._safety_repeats = 0
        if self._hang_up_after_playback:
            await self.end()
            return
        if self._held_text and not self._offered_code_again:
            held, self._held_text = self._held_text, ""
            if self._agent.has_pending and classify(held) is not Utterance.ABUSE:
                self._agent.note("held_text_dropped")  # a read-back waits for its own yes
            else:
                self._turn = {}
                await self._start_turn(held)
                return
        await self._listen_again()

    async def say_goodbye_and_hang_up(self, text: str) -> None:
        """Say a closing line, and end the call once it has played, unless it is interrupted."""
        self._hang_up_after_playback = True
        await self._say(text, ReplyKind.GOODBYE)

    async def _on_worker_error(self, message: p.WorkerError) -> None:
        await self._browser.send_json(
            {"type": "error", "code": message.code, "message": message.message}
        )
        if message.code == "stt_failed":
            await self._restore_volume()
            if self.state is CallState.LISTENING:
                self._arm_silence()  # nothing was heard: the clock was stopped for nothing
        if message.code == "tts_failed" and message.id is not None:
            self._pending.discard(message.id)
            if not self._pending and self._hang_up_after_playback:
                await self.end()  # the goodbye was decided; the page shows its text
            elif not self._pending:
                await self._listen_again()

    async def _listen_again(self) -> None:
        if self.state is CallState.ENDED:  # a late handler must not revive a call that has ended
            return
        self.state = CallState.LISTENING
        await self._browser.send_json({"type": "state", "state": "listening"})
        self._arm_silence()

    # -- silence (R-178, A-44) ------------------------------------------------------------------
    def _arm_silence(self) -> None:
        """Start the silence clock: 8 s to the reprompt, then 20 s more to the goodbye."""
        self._disarm_silence()
        delay = HANG_UP_AFTER_SECONDS if self._reprompted else REPROMPT_AFTER_SECONDS
        task = asyncio.ensure_future(self._after_silence(delay))
        self._silence_task = task
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _disarm_silence(self) -> None:
        task, self._silence_task = self._silence_task, None
        if task is not None:
            task.cancel()

    async def _after_silence(self, delay: float) -> None:
        await self._sleep(delay)
        self._silence_task = None  # this task is acting now; the next reply must not cancel it
        if self.state is not CallState.LISTENING or self._talked_over:
            return  # still speaking as the reply ended: their words, not silence, come next
        try:
            if self._reprompted:
                self._agent.note(CALL_ENDED_FOR_SILENCE)
                await self.say_goodbye_and_hang_up(SILENCE_GOODBYE)
            else:
                self._reprompted = True
                self._agent.note(SILENCE_REPROMPTED)
                await self._reprompt()
        except Exception as problem:  # noqa: BLE001 - a lost clock would leave the call open for ever
            logger.error("the silence clock failed: %s", type(problem).__name__)
            await self.end("Something went wrong on our side. Please call again.")

    async def _reprompt(self) -> None:
        """Ask if the patient is there. With a read-back waiting the read-back is asked again
        instead, so a yes to "are you still there?" can never be taken as a yes to the booking."""
        pending = self._agent.interrupt()
        if pending is None:
            await self._say(REPROMPT, ReplyKind.PLAIN)
            return
        self._agent.restate(pending)
        await self._say(REPEAT_READ_BACK + pending.read_back, ReplyKind.READ_BACK)

    # -- the speech worker dying (A-46, R-162, R-206 to R-209) ---------------------------------
    async def _send(self, message: p.Message, payload: bytes = b"") -> None:
        """Send to the worker. A worker that is gone or reloading is not an error here: `pump`
        learns of it from `receive` and recovers, and what was sent to it is dropped."""
        if not self._worker_up.is_set():
            return
        try:
            await self._worker.send(message, payload)
        except WorkerUnavailable:
            return

    async def _on_worker_lost(self, problem: WorkerUnavailable) -> None:
        """The worker is gone. Once per call, start it again, tell the patient and drop what was
        in flight; the second time, or if it will not start, end the call with a fixed line."""
        if self.state is CallState.ENDED:
            return
        logger.error("the speech worker was lost during a call: %s", problem.code)
        if self._hang_up_after_playback:  # the call was ending: there is nothing to restart for
            await self.end()
            return
        if self._restarts >= MAX_WORKER_RESTARTS:
            await self._give_up()
            return
        self._restarts += 1
        self._worker_up.clear()
        self._lost_while_thinking = self.state is CallState.THINKING
        self._disarm_silence()
        self._pending.clear()  # what was being said went with the worker; ids are never reused
        self._first_audio = {}
        self._ducked = self._awaiting_duck_report = self._talked_over = False
        self._agent.note(VOICE_WORKER_RESTARTED)
        await self._browser.send_json({"type": "stop"})  # the page drops what it had queued
        await self._browser.send_json(
            {"type": "error", "code": "worker_restarted", "message": WORKER_RESTARTED}
        )
        try:
            await self._worker.restart()
            if self._mode == "ptt":  # the new worker starts in automatic mode
                await self._worker.send(p.SetMode(mode=self._mode))
        except WorkerUnavailable as failed:
            logger.error("the speech worker could not be restarted: %s", failed.code)
            await self._give_up()
            return
        self._worker_up.set()
        if self.state is not CallState.THINKING:  # when thinking, `_respond` speaks once it is done
            await self._say_after_restart()

    async def _give_up(self) -> None:
        """There is no voice left to say it, so the closing line is shown, and the call ends."""
        self._agent.note(VOICE_WORKER_GAVE_UP)
        await self.end(WORKER_GAVE_UP)

    async def _say_after_restart(self) -> None:
        """Say what the patient is owed, in this order: an emergency message cut off, a read-back
        asked again (never a stale yes), a confirmation code not heard in full, or, for anything
        else, a request to say it again. Every line starts with the one fixed apology (A-46)."""
        speaking = self.state is CallState.SPEAKING
        playback, kind = self._playback, self._kind
        if speaking and self._reply_from_agent:  # the history keeps what was heard (R-200)
            self._agent.trim_last_reply(playback.heard_text())
        self._held_text, self._superseded, self._offered_code_again = "", [], False
        self._turn = {}
        if speaking and kind is ReplyKind.SAFETY:  # an emergency message is never cut (R-198)
            line = f"{WORKER_RESTARTED} {REPEAT_SAFETY}{self._last_spoken}"
            await self._say(line, ReplyKind.SAFETY, repeat=True)
            return
        if speaking and kind is ReplyKind.CODE and not playback.code_heard():
            self._undelivered_code = playback.code_text()
        pending = self._agent.interrupt()
        if pending is not None:  # whatever they say next is not an answer to a read-back unheard
            self._agent.restate(pending)
            line = f"{WORKER_RESTARTED} {REPEAT_READ_BACK}{pending.read_back}"
            await self._say(line, ReplyKind.READ_BACK)
        elif self._undelivered_code:
            line = f"{WORKER_RESTARTED} {REPEAT_CODE}{self._undelivered_code}"
            await self._say(line, ReplyKind.CODE)
        else:
            await self._say(f"{WORKER_RESTARTED} {ASK_AGAIN}", ReplyKind.PLAIN)

    # -- lifecycle -----------------------------------------------------------------------------
    def _spawn(self, work: Coroutine[Any, Any, None]) -> None:
        task = asyncio.ensure_future(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def end(self, reason: str | None = None) -> None:
        """End the call once: tell the caller why, stop our tasks, close the agent, signal."""
        if self.state is CallState.ENDED:
            return
        if reason:
            await self._browser.send_json({"type": "error", "code": "ended", "message": reason})
        playing_code = (
            self.state is CallState.SPEAKING
            and self._kind is ReplyKind.CODE
            and not self._playback.code_heard()
        )
        if self._undelivered_code or playing_code:  # the code was never heard in full (R-196)
            self._agent.note(CODE_NOT_DELIVERED)
        self.state = CallState.ENDED
        current = asyncio.current_task()
        for task in list(self._tasks):
            if task is not current:
                task.cancel()
        self._close_agent_when_idle()
        self.ended.set()

    def _close_agent_when_idle(self) -> None:
        """Close the agent after a turn still running in its thread has finished."""
        running = self._handling
        if running is None or running.done():
            self._agent.close()
            return

        def close(finished: asyncio.Future[str]) -> None:
            if not finished.cancelled():
                finished.exception()  # mark it retrieved; a late failure is not reported
            self._agent.close()

        running.add_done_callback(close)
