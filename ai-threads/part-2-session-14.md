# Part 2, session 14: Review interruption handling code

- Log: a subagent of the main session (principal-engineer-reviewer), converted from its own log
- First entry 2026-12-09 19:11 UTC; last entry 2026-12-09 19:14 UTC


## User — 2026-12-09 19:11 UTC

> Review in ~/Desktop/Coding/riverbend-scheduling-agent (branch feature/025-barge-in-and-interruptions; one docs commit plus uncommitted work): src/riverbend/voice/session.py (a call: browser, worker, agent; now full duplex), src/riverbend/voice/interruptions.py (pure policy), src/riverbend/voice/worker/loop.py (three threads: reader, recogniser, speaker; cancel), src/riverbend/voice/protocol.py (version 2), src/riverbend/voice/turns.py (speech confirmation), src/riverbend/voice/web/playback.js and app.js (page: duck, unduck, stop, progress), and the agent-core hooks in src/riverbend/agent/orchestrator.py (interrupt, restate, checkpoint, rollback, trim_last_reply, commits_made) and tools.py (committing flag). Design: docs/ASSUMPTIONS.md A-43 and docs/VOICE.md 'Interruptions'. Hunt for: races in the asyncio session (a transcript or SpeechConfirmed arriving in an unexpected state; `_ducked` stuck on; the duck never undone if no transcript arrives; `_pending` cleared while SynthDone still arrives; `_held_text` lost or handled twice; `_offered_code_again` interplay with `_after_playback`; `_superseded` consumed in the wrong turn; a second `_respond` task started while one runs; `end()` during any of these), the thread model in worker/loop.py (shared `_detector`/`_vad` only on the reader thread? `_turn_id` increment on the recogniser thread; cancelled set growing; a cancel that arrives before its request is queued; the sentinel/join on EOF; exceptions in the threads killing them silently), `Agent.rollback` correctness (does restoring `state.__dict__` break the ToolBox's references to nested objects? Does deep-copying `state` while another thread mutates it race with `handle` still running in its thread when `checkpoint()` is called inside `_respond` loop iteration 2?), `trim_last_reply` mutating history that may be a different turn than intended, safety: can the emergency path ever be cut or skipped; can a 'yes' ever commit a read-back the patient did not fully hear (including after restate, after rollback, after a merge); can an interruption lose the confirmation code with no event; page: progress timer leak, stop() then late reply_done, positions when context is suspended. Give exact scenarios (state, event order, result). You may run read-only python with `uv run python -c`. Report at most 7 blocker/major findings.


## Assistant — 2026-12-09 19:11 UTC

- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/session.py`
↳ 1 """One phone-style call: the browser, the speech worker and the agent core, joined (R-166).
  2
  3 The microphone is always open (R-167). States: LISTENING (waiting for the patient), THINKING (a
  … (474 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/interruptions.py`
↳ 1 """What an interruption means, decided from plain data (A-43, R-194 to R-200).
  2
  3 Pure logic: words and numbers in, a verdict out. The session (`session.py`) does the I/O. The rules
  … (169 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/loop.py`
↳ 1 """The worker's message loop: protocol frames in, speech events and audio out (A-33, A-43, R-201).
  2
  3 Three threads, so the worker keeps hearing the microphone while it speaks:
  … (276 more lines)
- `Glob` `.claude/rules/*`
↳ .claude/rules/api.md
  .claude/rules/engineering.md
  .claude/rules/docs-and-git.md
  … (2 more lines)
- `Grep` `def (interrupt|restate|checkpoint|rollback|trim_last_reply|commits_made|committing|has_pending|last_reply_was_safety|handle|close|note)\b|class Checkpoint`
↳ 66:class Checkpoint:
  114: def handle(self, text: str) -> str:
  138: def interrupt(self) -> Pending | None:
  … (9 more lines)
- `Grep` `committing|commits`
↳ 264: committing: bool = False # a commit is running against the API (voice must not cancel it)
  659: self.committing = True
  663: self.committing = False
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/web/playback.js`
↳ 1 // Plays the assistant's speech and reports how much of each segment the patient has heard
  2 // (A-43, R-200). Segments are sentences; the server names each with a "segment" message and then
  3 // sends its audio. The controller can lower the volume ("duck") when the patient starts to speak,
  … (92 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/agent/orchestrator.py`
↳ 55
  56
  57 @dataclass(frozen=True)
  … (167 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/agent/tools.py`
↳ 240
  241
  242 def _error(code: str, message: str, next_step: str) -> ToolResult:
  … (47 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/agent/tools.py`
↳ 630 "Do not make the change again. Tell the patient, and offer to check "
  631 "their appointment by looking it up, or a staff handoff.",
  632 ) from problem
  … (47 more lines)
- `Grep` `playback|progress|stop|duck|reply_done|segment|setInterval|clearInterval`
↳ 1:import { Playback } from "/playback.js";
  15:let playback = null; // plays the reply and reports how much of each sentence was heard
  16:let reporter = null; // sends playback progress while there is speech to report
  … (16 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/agent/orchestrator.py`
↳ 219 # ----- the loop -------------------------------------------------------------
  220
  221 def _converse(self, text: str) -> str:
  … (68 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/web/app.js`
↳ 55 socket.onmessage = onServerMessage;
  56 socket.onclose = endCall;
  57 callButton.textContent = "Hang up";
  … (72 more lines)
- `Grep` `class ConversationState|class Pending|^ [a-z_]+:|def (note_patient_text|spend_choice)`
↳ 18: handle: str
  19: type_id: str
  20: start: str # ISO-8601 with offset, exactly as the API returned it
  … (47 more lines)
- `Grep` `SpeechConfirmed|CONFIRM|class TurnDetector|def (feed|reset|set_mode|press|release)`
↳ 43:class SpeechConfirmed:
  58:TurnEvent = SpeechStarted | SpeechConfirmed | TurnEnded | TurnDropped
  62:class TurnDetector:
  … (7 more lines)
- `Grep` `duck|volume|15 ?%|heard`
↳ 66:[Omitted long matching line]
  68:[Omitted long matching line]
  71:[Omitted long matching line]
- `Grep` `on_control|on_microphone|pump|ValueError|except`
↳ 75: except WorkerUnavailable as problem:
  135: except VoiceError as problem:
  145: group.create_task(session.pump())
  … (6 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/server.py`
↳ 120 ("/", "index.html", "text/html"),
  121 ("/app.css", "app.css", "text/css"),
  122 ("/app.js", "app.js", "text/javascript"),
  … (70 more lines)
- `Grep` `A-43`
↳ 71:[Omitted long matching line]
- `Grep` `^\s+[a-z_]+ = (self\.)?state\.[a-z_]+\s*$`
↳ 355: last = self.state.last_query
  636: pending = self.state.pending
- `Grep` `def is_explicit_affirmation`
↳ 128:def is_explicit_affirmation(text: str, action: str | None = None) -> bool:
  129- """True only for a clear yes, optionally restating `action` (booking, cancellation, ...)."""
  130- normalised = _normalise(text)
  … (6 more lines)
- `SubagentHandback` `Static read only; I ran nothing. The findings are in priority order. Assumption: I could not read A-43 (the grep matched only long lines), so findings 2 and 3 …`
↳ {"success":true,"message":"Report delivered to your caller."}
