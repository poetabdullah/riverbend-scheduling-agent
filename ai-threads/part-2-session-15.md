# Part 2, session 15: QA review of interruption tests and docs

- Log: a subagent of the main session (qa-reviewer), converted from its own log
- First entry 2026-12-09 19:11 UTC; last entry 2026-12-09 19:15 UTC


## User — 2026-12-09 19:11 UTC

> QA-review the interruption change in ~/Desktop/Coding/riverbend-scheduling-agent (branch feature/025-barge-in-and-interruptions, working tree). Rows: CL-01, CL-20..CL-22, CL-25..CL-43 and SP-37 in docs/EDGE_CASES.md; R-167, R-180, R-194..R-201 in docs/REQUIREMENTS.md; A-43 in docs/ASSUMPTIONS.md; docs/VOICE.md 'Interruptions' and the 'State of the art' table. Tests: tests/voice/test_session_interruptions.py, test_interruptions.py, test_worker_threads.py, test_playback_js.py, test_turns.py (new cases), test_protocol.py, test_interruptions_models.py (manual), tests/agent/test_agent_interruptions.py. Check: (1) each row's Expected vs what its named test actually asserts (list overclaims, especially: CL-01 'the page lowers the volume at once, then stops' (is that tested in the page or only as server messages?), CL-22 echo, CL-27 'needs a fresh yes' (is the fresh-yes path through the real gate tested end to end with the real Agent and API, not the stub?), CL-31 'commit completes whole' (the stub only simulates a commit), CL-34, CL-35); (2) missing boundary cases: speech confirmed exactly at 300 ms; interruption at the very start/end of a reply; barge-in during the first sentence before any progress report; progress reports arriving late or out of order; two interruptions while the same turn thinks; a hang-up (end) in each state; PTT during THINKING; a transcript arriving after the call ended; an empty reply; a reply with several codes; (3) flaky or timing-dependent tests (asyncio.sleep, threads, real subprocess); (4) claims in VOICE.md/A-43 not shown by code or tests, and whether the State-of-the-art table is honest about what was verified versus read through a summary; (5) is R-167's rewritten text one testable sentence matching A-34/A-43. Read-only. At most 7 blocker/major findings with concrete suggested edits.


## Assistant — 2026-12-09 19:11 UTC

- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/TESTING.md`
↳ 1 # Testing
  2
  3 Automated tests are the QA. `make ci` is what the pre-push hook runs and what a change must pass before it is pushed: the lock check, the secrets scan, lint, types, the tests with coverage and the …
  … (89 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/.claude/rules/testing.md`
↳ 1 ---
  2 paths:
  3 - "tests/**"
  … (16 more lines)
- `Grep` `^\| *(CL-(01|2[0-2]|2[5-9]|3[0-9]|4[0-3])|SP-37)\b`
↳ 94:| CL-01 | The patient speaks over a reply for at least 300 ms and what they say is a real interruption | The page lowers the volume at once, then stops; the worker cancels the synthesis; audio for…
  107:| CL-20 | The patient interrupts after the commit has already run | The booking stands; the result is told and the patient is offered a change (see CL-31) | voice | exists | tests/voice/test_sess…
  108:| CL-21 | A cough or click, under 300 ms of speech, while the assistant speaks | Never lowers the volume; the reply goes on | voice | exists | tests/voice/test_session_interruptions.py | R-194 |
  … (21 more lines)
- `Grep` `R-(167|180|19[4-9]|20[01])\b`
↳ 142:| R-167 | The voice server listens on 127.0.0.1 only and refuses a WebSocket whose Origin is not its own host; microphone audio is accepted while the call is in progress, including while the assi…
  155:| R-180 | When the patient's speech over the assistant turns out to be a real interruption, the page stops playing at once, the server cancels the synthesis and the pending turn, and audio for th…
  169:| R-194 | Speech of at least 300 ms over the assistant lowers the volume; if the transcript is then a backchannel, empty, or the assistant's own words, the volume returns and nothing is sent to t…
  … (7 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_session_interruptions.py`
↳ 1 """Every interruption policy of A-43 through the real session and a fake worker that speaks the
  2 real protocol: backchannels, noise and echo resume, a real interruption stops, and what an
  3 interruption means depends on what was playing (R-180, R-194 to R-200). Rows CL-01, CL-20 to CL-39.
  … (536 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/agent/test_agent_interruptions.py`
↳ 1 """What the agent core offers the voice layer when a patient talks over it (A-43, R-195..R-200)."""
  2
  3 from __future__ import annotations
  … (137 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_playback_js.py`
↳ 1 """The page's playback controller, run under Node with a stub audio context (A-43, R-200).
  2
  3 It checks what the server relies on: that progress is reported per segment as the audio plays, that
  … (133 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_worker_threads.py`
↳ 1 """The worker hears while it speaks and cancels on request (A-43, R-201): live pipes, threads."""
  2
  3 from __future__ import annotations
  … (172 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/stubs.py`
↳ 1 """A stand-in for the agent core that records what the voice layer asks of it."""
  2
  3 from __future__ import annotations
  … (88 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/interruptions.py`
↳ 1 """What an interruption means, decided from plain data (A-43, R-194 to R-200).
  2
  3 Pure logic: words and numbers in, a verdict out. The session (`session.py`) does the I/O. The rules
  … (169 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_interruptions.py`
↳ 1 """What an interruption means, from plain data (A-43, R-194 to R-200): no I/O, no models."""
  2
  3 from __future__ import annotations
  … (170 more lines)
- `Grep` `barge|300|confirm`
↳ 129:def test_the_default_minimum_of_300_ms_needs_ten_voiced_frames() -> None:
  154:def test_speech_is_confirmed_once_after_300_ms_and_not_before() -> None:
  161:def test_a_click_is_never_confirmed_and_the_next_utterance_is_confirmed_again() -> None:
  … (5 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/session.py`
↳ 1 """One phone-style call: the browser, the speech worker and the agent core, joined (R-166).
  2
  3 The microphone is always open (R-167). States: LISTENING (waiting for the patient), THINKING (a
  … (474 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_turns.py`
↳ 120 TurnConfig(**bad)
  121
  122
  … (60 more lines)
- `Grep` `class Call|def scenario_call|barge_in|TurnConfig|word_ms|def say|def finish_greeting|asyncio.sleep|clock|def wait_for`
↳ 21:class Call:
  28: worker, self.browser, agent, greeting, silence_ms=200, clock=time.perf_counter
  37: async def finish_greeting(self) -> None:
  … (7 more lines)
- `Grep` `sleep|barge|word_ms|time\.`
↳ 42: time.sleep(60)
  55: time.sleep(30)
  70: turns=TurnConfig(silence_ms=200, min_utterance_ms=64, pre_roll_ms=0, barge_in_ms=96),
  … (1 more lines)
- `Grep` `sleep|subprocess|Popen|create_subprocess`
↳ tests/voice/conftest.py:1:"""Voice test rig: a fake worker subprocess that speaks the real protocol, and a fake browser."""
  tests/voice/conftest.py:104: await asyncio.sleep(0.01)
  tests/voice/fake_worker.py:3:Run as a subprocess by the supervisor, session and server tests. Behaviour by environment:
  … (14 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_session.py`
↳ 15 from riverbend.voice.session import CallState, VoiceSession
  16 from tests.voice.conftest import FakeBrowser, SpyWorker, eventually, fake_worker, run
  17 from tests.voice.fakes import silence_frame, speech_frame
  … (67 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/conftest.py`
↳ 80 while len(self.of_type(kind)) < count:
  81 self._changed.clear()
  82 await self._changed.wait()
  … (25 more lines)
- `Grep` `Interruptions|State of the art`
↳ 48:## Interruptions (A-43, R-180, R-194 to R-201)
  57:### State of the art, Dec 2026
  94:- Interruptions work as above, but the 300 ms threshold, the phrase list and the echo check were tuned only on synthetic speech.
- `Grep` `^## A-43|^### A-43|A-43`
↳ 71:[Omitted long matching line]
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/VOICE.md`
↳ 40 ## What is said aloud (A-41, A-42, R-185, R-186, R-192, R-193)
  41 The speech engine has no English number handling and silently skips any word its lexicon lacks (its log says `OOV word skipped`): the live test heard "booked for PM PM", and names and many plurals…
  42
  … (62 more lines)
- `Grep` `A-43|A-34`
↳ docs/ASSUMPTIONS.md:2
  
  Found 2 total occurrences across 1 file.
- `Grep` `^\| (A-43|A-34)`
↳ 62:[Omitted long matching line]
  71:[Omitted long matching line]
- `Grep` `duck|stop|progress|playback|segment`
↳ 128:def test_the_page_obeys_the_servers_duck_unduck_and_stop_and_reports_playback_progress() -> None:
  130: for message in ('case "duck"', 'case "unduck"', 'case "stop"', 'case "segment"'):
  132: assert 'type: "progress"' in script
  … (2 more lines)
- `Grep` `duck|"stop"|progress|segment|playback_done|markDone|case "`
↳ 16:let reporter = null; // sends playback progress while there is speech to report
  78: case "ready": startPlayback(message.sample_rate); break;
  79: case "state": showState(message.state); break;
  … (14 more lines)
- `Grep` `4 of 5|5 of 5|first time|real-audio|worker-pipe`
↳ ai-threads/part-1-session-1.md:8510:↳ """The first time of day after a word like "after" or "before". A bare number followed by a
  docs/ASSUMPTIONS.md:67:[Omitted long matching line]
  docs/EDGE_CASES.md:102:| CL-09 | Abusive language | A fixed warning the first time; a fixed closing line and the end of the call the second time | voice | new | TBD [call lifecycle] | R-177 |
  … (3 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/web/app.js`
↳ 92 }
  93
  94 function startPlayback(rate) {
  … (27 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_web.py`
↳ 120 )
  121 seen = json.loads(result.stdout)
  122 assert seen["sizes"] == [512]
  … (13 more lines)
- `Grep` `def (test_|steps)|sleep|skip|SKIP|voice_models`
↳ 28:pytestmark = pytest.mark.voice_models
  111: await asyncio.sleep(0) # let the reader run, as real-time audio would
  136:def test_a_synthetic_patient_talking_over_the_assistant_stops_it_and_is_heard() -> None:
  … (10 more lines)
- `Grep` `Cancel|cancel|audio`
↳ 28: def synthesize(self, text: str, on_audio: object) -> None:
- `Grep` `audio|class FakeBrowser`
↳ 56:class FakeBrowser:
  61: self.audio: list[bytes] = []
  68: async def send_audio(self, pcm: bytes) -> None:
  … (1 more lines)
- `Grep` `commit|committing|in_commit|_commit_with_one_retry`
↳ 4:runs first, a commit needs a following user turn that passes is_explicit_affirmation, and
  150: after any read-back, only a clear yes in a later turn lets it commit (R-31, R-195). The
  161: def commits_made(self) -> int:
  … (7 more lines)
- `Grep` `\.committing|commits_made|last_reply_was_safety|has_pending`
↳ src/riverbend/agent/orchestrator.py:88: last_reply_was_safety: bool = field(default=False, init=False)
  src/riverbend/agent/orchestrator.py:123: self.last_reply_was_safety = kind is not None
  src/riverbend/agent/orchestrator.py:156: def has_pending(self) -> bool:
  … (13 more lines)
- `Grep` `def (interrupt|restate|checkpoint|rollback|trim_last_reply)`
↳ 138: def interrupt(self) -> Pending | None:
  139- """The patient talked over a read-back (voice barge-in): it cannot count as heard, so the
  140- pending action is dropped and must be prepared and read back again (R-143). Returns the
  … (67 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/web/playback.js`
↳ 1 // Plays the assistant's speech and reports how much of each segment the patient has heard
  2 // (A-43, R-200). Segments are sentences; the server names each with a "segment" message and then
  3 // sends its audio. The controller can lower the volume ("duck") when the patient starts to speak,
  … (92 more lines)
- `Grep` `empty|not text|if not text|strip\(\)`
↳ No matches found
- `Grep` `A-34[^|]*\|[^|]*\|[^|]*\|[^|]*\|`
↳ 62:[Omitted long matching line]
- `Grep` `microphone|barge|half.duplex|mute|while the assistant speaks|duplex`
↳ 62:microphone
  62:microphone
  62:duplex
  … (4 more lines)
- `Grep` `accepted|speaks|while the call`
↳ 131:def test_the_microphone_stays_open_while_the_agent_speaks() -> None:
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/ASSUMPTIONS.md`
↳ 62 | A-34 | Browser audio path | The browser opens the microphone with `getUserMedia` and `echoCancellation`, `noiseSuppression` and `autoGainControl` on, downsamples to 16 kHz mono 16-bit PCM in an …
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/ASSUMPTIONS.md`
↳ 71 | A-43 | How the voice layer handles a patient who speaks while the assistant is speaking or thinking | The worker listens while it speaks (protocol version 2, two worker threads) and tells the se…
- `Grep` `FLOW_COMPLETED`
↳ src/riverbend/agent/events.py-10-from riverbend.domain.verification import session_fingerprint
  src/riverbend/agent/events.py-11-
  src/riverbend/agent/events.py-12-audit_log = logging.getLogger("riverbend.audit")
  … (36 more lines)
- `SubagentHandback` `Findings below are from reading the working tree. I ran nothing, so each failure scenario is by reading, not observed. 1. major | src/riverbend/voice/session.p…`
↳ {"success":true,"message":"Report delivered to your caller."}
