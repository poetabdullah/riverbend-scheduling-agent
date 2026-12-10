# Part 2, session 18: QA review of lifecycle tests and docs

- Log: a subagent of the main session (qa-reviewer), converted from its own log
- First entry 2026-12-10 13:31 UTC; last entry 2026-12-10 13:33 UTC


## User — 2026-12-10 13:31 UTC

> QA-review the change in ~/Desktop/Coding/riverbend-scheduling-agent (branch feature/026-silence-closing-and-abuse, uncommitted working tree). Rows: CL-02 to CL-06, CL-09, CL-19, CL-24, CL-45 to CL-53 in docs/EDGE_CASES.md; R-176 to R-179 in docs/REQUIREMENTS.md; A-39 and A-44 in docs/ASSUMPTIONS.md; docs/VOICE.md section 'How a call ends, and silence' (including its source table) and the Limitations list. Tests: tests/voice/test_lifecycle.py, tests/voice/test_session_lifecycle.py (silence clock on a FakeSleep in tests/voice/stubs.py), the Call harness in tests/voice/test_session.py, tests/voice/corpus.py. Code under test: src/riverbend/voice/lifecycle.py and src/riverbend/voice/session.py.
> Check: (1) each row's Expected vs what its named test really asserts (overclaims; CL-05 says '8 s then 20 s more' — does a test prove the real constants 8.0 and 20.0 rather than only the fake?; CL-06 '30 s' — is the real 30 s limit wired from config to the session in server.py/main.py and tested anywhere?; CL-24 'no abuse counted'; CL-52). (2) boundary and missing cases: closing phrase/abuse as held text or merged with an offered-code reply; a closing phrase with an offered code pending; silence while a hang-up is already pending; reprompt interrupted by the patient speaking over it; silence in push-to-talk after a key-up with an empty utterance; second abuse arriving as a barge-in over the first warning; abuse inside a THINKING-superseded utterance (speech while the agent is thinking goes through `_transcript_while_thinking`, not the new gate — is abuse/closing said while thinking ever handled?); a closing phrase said while the agent is THINKING; transcripts after the call ended; case and punctuation variants (curly apostrophes, 'GOODBYE!!!', numbers). (3) flaky or timing tests (asyncio.sleep(0) loops in FakeSleep.until_waiting, `eventually`, real subprocess worker, word_ms=500 making tests slow — total file time?). (4) claims in the docs not shown by tests: e.g. 'each rule's test fails when the rule is removed' (the author did mutation checks by hand — they are not committed; say if the sentence is a claim the repo cannot show), the false-positive lists. (5) whether A-44's phrase lists match the code in lifecycle.py exactly (every phrase named in A-44 exists in `_CLOSING`/`_ABUSE`; nothing in the code that A-44 doesn't mention). Read-only. At most 7 blocker/major findings with concrete suggested edits.


## Assistant — 2026-12-10 13:31 UTC

- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/lifecycle.py`
↳ 1 """How a call ends and what the voice layer says without the model (A-39, A-44, R-176 to R-179).
  2
  3 Pure functions and fixed lines. A closing phrase, abuse and silence are decided here from the
  … (130 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_lifecycle.py`
↳ 1 """When a turn is a goodbye, abuse or an emergency, and the fixed lines that answer them
  2 (A-39, A-44; R-176, R-177; rows CL-02, CL-09, CL-19, CL-24, CL-45 to CL-47, CL-53)."""
  3
  … (142 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_session_lifecycle.py`
↳ 1 """How a call ends, through the real session and a fake worker: a closing phrase, abuse, silence,
  2 and an utterance that ran too long (A-39, A-44; R-176 to R-179; rows CL-02 to CL-06, CL-09,
  3 CL-19, CL-24, CL-45 to CL-52). No model is called for any of them, and the silence clock runs on
  … (344 more lines)
- `Grep` `CL-(0[2-6]|09|19|24|4[5-9]|5[0-3])\b`
↳ 95:| CL-02 | Only a closing phrase ("bye", "goodbye", "that's all", "I'm done", "hang up", "drop the call") with nothing pending | One fixed goodbye, then the server ends the call after it plays | vo…
  96:| CL-03 | A closing phrase with a read-back pending | Counts as a no; the call goes on | voice | exists | tests/voice/test_session_lifecycle.py | R-176 |
  97:| CL-04 | The agent's own text says goodbye | The call does not end by itself | voice | exists | tests/voice/test_session_lifecycle.py | R-176 |
  … (14 more lines)
- `Grep` `lifecycle|silence|max_utterance|MAX_UTTERANCE|abuse|closing|REPROMPT|_transcript_while_thinking|HANG_UP`
↳ src/riverbend/voice/main.py:101: silence_ms=settings.turns.silence_ms,
  src/riverbend/voice/main.py:102: max_utterance_ms=settings.turns.max_utterance_ms,
  src/riverbend/voice/server.py:72: silence_ms: int,
  … (52 more lines)
- `Grep` `A-44|A-39`
↳ 67:[Omitted long matching line]
  68-[Omitted long context line]
  69-[Omitted long context line]
  … (3 more lines)
- `Grep` `class FakeSleep`
↳ 89:class FakeSleep:
  90- """The session's `sleep`: it waits until the test fires it, so no test waits in real time."""
  91-
  … (28 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/session.py`
↳ 215 async def _on_worker(self, message: p.Message, payload: bytes) -> None:
  216 match message:
  217 case p.SpeechStart():
  … (397 more lines)
- `Grep` `A-44`
↳ 72:A-44
- `Grep` `max_utterance_ms`
↳ src/riverbend/voice/main.py:102: max_utterance_ms=settings.turns.max_utterance_ms,
  src/riverbend/voice/server.py:73: max_utterance_ms: int = 30_000,
  src/riverbend/voice/server.py:107: await _run_call(socket, worker, agent_factory, silence_ms, max_utterance_ms)
  … (16 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/session.py`
↳ 105 LISTENING = "listening"
  106 THINKING = "thinking"
  107 SPEAKING = "speaking"
  … (57 more lines)
- `Grep` `A-44`
↳ 72:[Omitted long matching line]
- `Grep` `How a call ends, and silence`
↳ 74:## How a call ends, and silence (A-39, A-44, R-176 to R-179)
- `Grep` `^\| A-44`
↳ 72:[Omitted long matching line]
- `Grep` `audio_ms|too_long`
↳ src/riverbend/voice/protocol.py:100: audio_ms: int
  src/riverbend/voice/protocol.py:119: first_audio_ms: int
  src/riverbend/voice/protocol.py:121: audio_ms: int
  … (3 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/VOICE.md`
↳ 70 | Echo cancellation in the browser, not a server-side canceller | WebRTC `echoCancellation` (already requested, A-34) | Yes, plus a transcript check as a second line (a transcript that is the assi…
  71
  72 Not yet in this table and still to be built: streaming speech recognition (it needs a streaming model that runs through sherpa-onnx on this Mac), and the Claude API features the brief lists (turn-…
  … (57 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/ASSUMPTIONS.md`
↳ 72 | A-44 | The exact rules for a closing phrase, abuse and silence | **Closing.** An utterance is a closing phrase only if, after dropping punctuation, apostrophes and small words at its start or en…
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/turns.py`
↳ 20
  21
  22 @dataclass(frozen=True)
  … (17 more lines)
- `Grep` `audio_ms=|TurnConfig\(|\.audio_ms`
↳ src/riverbend/voice/config.py:35: defaults = TurnConfig()
  src/riverbend/voice/config.py:39: turns=TurnConfig(
  src/riverbend/voice/interruptions.py:126: return self.audio_ms is not None and self.played_ms >= self.audio_ms - PLAYED_TOLERANCE_MS
  … (13 more lines)
- `Grep` `GOODBYE|hang_up|call_ended|abuse|bye`
↳ 367:# ----- a goodbye (R-199) ---------------------------------------------------------------------
  368:def test_a_goodbye_that_is_not_interrupted_ends_the_call_after_it_has_played() -> None:
  371: await call.session.say_goodbye_and_hang_up("Goodbye and take care.")
  … (2 more lines)
- `Grep` `def eventually|word_ms|audio_ms`
↳ tests/voice/conftest.py:40: word_ms: int = 10,
  tests/voice/conftest.py:46: "FAKE_WORD_MS": str(word_ms),
  tests/voice/conftest.py:99:async def eventually(condition: Callable[[], bool], timeout: float = 10.0) -> None:
  … (3 more lines)
- `Grep` `^WORD_MS|^LONG`
↳ 20:WORD_MS = 500
  21:LONG = "First part here. Second part here. Third part here." # three sentences of 1500 ms
  22-
  … (2 more lines)
- `Grep` `FAKE_WORD_MS`
↳ tests/voice/conftest.py-44- "FAKE_MODE": mode,
  tests/voice/conftest.py-45- "FAKE_STT": json.dumps(stt or []),
  tests/voice/conftest.py:46: "FAKE_WORD_MS": str(word_ms),
  … (26 more lines)
- `SubagentHandback` `major | src/riverbend/voice/session.py:379-388, 444-452 (no test, no row) | Closing or abuse said while the agent is THINKING never reaches the new gate. `_tra…`
↳ {"success":true,"message":"Report delivered to your caller."}
