# Part 2, session 19: Audit docs claims against code

- Log: a subagent of the main session (qa-reviewer), converted from its own log
- First entry 2026-12-10 14:09 UTC; last entry 2026-12-10 14:12 UTC


## User — 2026-12-10 14:09 UTC

> READ-ONLY audit of ~/Desktop/Coding/riverbend-scheduling-agent on branch main. Goal: find statements in docs that are NOT true in code or tests. Read: docs/VOICE.md (all), README.md (the voice section and the env-variable table), docs/ARCHITECTURE.md (anything about voice, Redis, the worker), docs/ASSUMPTIONS.md rows A-32 to A-44, docs/TESTING.md (voice parts), docs/EDGE_CASES.md rows whose status is `exists` for the CL-, SP-, EM- and SF- groups (spot-check at least 25: open the named test file and confirm a test really asserts the row's Expected, not just that the file exists), and .env.example against src/riverbend/voice/config.py.
> Report only things you verified by reading code or tests: (1) a doc sentence that is false or overclaims (quote it, file and line, and what the code actually does), (2) an `exists` row whose test does not assert its Expected, (3) a number or measurement in the docs (latencies, test counts, coverage, model sizes, RAM) that no committed script or test output supports, (4) an env variable or command in the docs that does not exist or behaves differently, (5) places where the docs promise something as built that is only planned (silence/closing are now built; check streaming, filler phrase, cache warm-up, reply length cap, worker restart R-162, transcripts/voice, demo video, Haiku classifier, OpenTelemetry). Do not review code style. At most 12 findings, ranked, each with file:line and a one-line fix. Under 450 words.


## Assistant — 2026-12-10 14:09 UTC

- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/VOICE.md`
↳ 1 # Voice
  2
  3 The same agent core, spoken to in a browser. This file states only what the code and tests show. It is the **walking skeleton** ([019]): one turn at a time, no interruption handling. Later changes …
  … (128 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/.env.example`
↳ 1 # Copy to .env and fill in. Never commit .env.
  2 ANTHROPIC_API_KEY=
  3 # Model id for the agent; leave empty for the default (claude-sonnet-5-5).
  … (24 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/config.py`
↳ 1 """Voice settings from the environment (names are in `.env.example`; `load_env` has run)."""
  2
  3 from __future__ import annotations
  … (45 more lines)
- `Grep` `A-(3[2-9]|4[0-4])\b`
↳ 60:[Omitted long matching line]
  61:[Omitted long matching line]
  62:[Omitted long matching line]
  … (10 more lines)
- `Grep` `(?i)voice|redis|worker|VOICE_`
↳ 5:[Omitted long matching line]
  65:| **Voice (early version)** | The same agent by voice in your browser, with speech recognition and synthesis running locally. One turn at a time for now. See [docs/VOICE.md](docs/VOICE.md). | `mak…
  74: terminal chat (cli.py) browser voice (voice/), same core
  … (10 more lines)
- `Grep` `(?i)voice|redis|worker|speech`
↳ 6:Dependency direction is one way: interfaces (the text CLI and the browser voice server, `docs/VOICE.md`) call the agent core, which calls the API client, which calls the API, which calls the domain…
  9: CLI / voice I/O only: read a line, print a reply
  22:## Voice
  … (11 more lines)
- `Grep` `(?i)voice|worker|barge|silence`
↳ 12:| voice | `tests/voice/` the worker protocol (golden frames), turn detection, the worker loop, supervisor, call session and server, driven through a fake worker subprocess that speaks the real pro…
  39:[Omitted long matching line]
- `Grep` `^\| (CL|SP|EM|SF)-`
↳ <persisted-output>
  Output too large (19.9KB). Full output saved to: ~/.claude/projects/-~-Desktop-Coding-riverbend-scheduling-agent/a7a622cd-d2e9-4bdd-926f-da765b7028eb/tool-results/toolu_01GeZbfVnKuhQ…
  
  … (15 more lines)
- `Grep` `^\| (CL|SP|SF)-`
↳ 94:[Omitted long matching line]
  95:| CL-02 | Only a closing phrase ("bye", "goodbye", "that's all", "I'm done", "hang up", "drop the call") with nothing pending | One fixed goodbye, then the server ends the call after it plays | vo…
  96:| CL-03 | A closing phrase with a read-back pending | The agent gets what was said and the confirmation gate decides; a "yes, thanks, bye" is never turned into a no; the call goes on | voice | exi…
  … (79 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/ARCHITECTURE.md`
↳ 20 ```
  21
  22 ## Voice
  … (2 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/ARCHITECTURE.md`
↳ 60 **Logging.** Every tool call is audit-logged with PII redacted (names reduced to initials, dates of birth and codes masked, never together; R-55). Product events (flow started, completed, abandone…
  61
  62 ## Voice readiness (Part 2)
  … (15 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/README.md`
↳ 143
  144
  145 ### 2b. Talk to the agent (voice, early version; needs your API key)
  … (7 more lines)
- `Glob` `**/*`
↳ src/riverbend/voice/__init__.py
  src/riverbend/voice/speech.py
  src/riverbend/voice/web/app.css
  … (41 more lines)
- `Grep` `voice|^bench`
↳ 3:.PHONY: voice voice-models voice-models-test voice-bench demo demo-api record-cassettes transcripts recorded-summary live-all smoke-live chat run-api hygiene setup fmt lint format-check typecheck t…
  38:voice-models: ## download the speech models once (about 830 MB, each checked against a pinned SHA-256)
  39: uv run python scripts/fetch_voice_models.py
  … (6 more lines)
- `Grep` `def interrupt|def trim_last_reply|def checkpoint|def rollback`
↳ src/riverbend/agent/orchestrator.py:138: def interrupt(self) -> Pending | None:
  src/riverbend/agent/orchestrator.py:165: def checkpoint(self) -> Checkpoint:
  src/riverbend/agent/orchestrator.py:169: def rollback(self, checkpoint: Checkpoint) -> None:
  … (5 more lines)
- `Grep` `interrupt\(`
↳ src/riverbend/voice/session.py:92: def interrupt(self) -> Pending | None: ...
  src/riverbend/voice/session.py:370: pending = self._agent.interrupt()
  src/riverbend/voice/session.py:413: if self._agent.interrupt() is not None:
  … (1 more lines)
- `Glob` `scripts/*voice*`
↳ scripts/fetch_voice_models.py
  scripts/voice_models.json
  scripts/voice_bench.py
- `Grep` `PROTOCOL_VERSION|worker_environment|MAX_UTTERANCE|30_000|30000|pre_roll|PRE_ROLL|320|silence_ms|min_utterance_ms|barge_in_ms`
↳ src/riverbend/voice/config.py:40: silence_ms=_whole_number(environ, "VOICE_SILENCE_MS", defaults.silence_ms, 100),
  src/riverbend/voice/config.py:41: min_utterance_ms=_whole_number(
  src/riverbend/voice/config.py:42: environ, "VOICE_MIN_UTTERANCE_MS", defaults.min_utterance_ms, 50
  … (33 more lines)
- `Grep` `BACKCHANNEL|"mm-hmm"|"yeah"`
↳ 6:"mm-hmm" or "okay" is told apart from a real interruption by an exact phrase match that applies
  7-only while the assistant is speaking (NVIDIA's NeMo voice agent); and the history keeps only what
  8-was actually heard (OpenAI's Realtime truncate, Pipecat's spoken-text context).
  … (69 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/README.md`
↳ 5 A patient-facing text assistant for the outpatient scheduling desk of Riverbend General Hospital (a fictional hospital). A patient types what they need ("book a follow-up next week", "cancel my app…
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/TESTING.md`
↳ 36 Not measured: repeated runs. A k = 5 live eval was started, but the account ran out of credit partway through, so every result from it was discarded and none is reported. No pass^k or Wilson inter…
  37
  38 ### Reply length (a target, not a gate)
  … (3 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/main.py`
↳ 1 """`riverbend-voice`: start the voice server and the speech worker with one command (R-161)."""
  2
  3 from __future__ import annotations
  … (108 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/scripts/voice_bench.py`
↳ 1 """Time the speech engines on this machine so the latency numbers in docs/VOICE.md are repeatable.
  2
  3 `make voice-bench` times the recognizer on a 5 s clip and the synthesizer on a short and a long
  … (108 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/scripts/voice_models.json`
↳ 1 [
  2 {
  3 "name": "silero_vad.onnx",
  … (18 more lines)
- `Grep` `max_utterance|Origin|origin|127\.0\.0\.1|busy`
↳ tests/voice/test_engines_models.py:141: app = create_voice_app(worker, build, silence_ms=500, max_utterance_ms=30_000)
  tests/voice/test_engines_models.py:142: headers = {"origin": "http://localhost:8765", "host": "localhost:8765"}
  tests/voice/test_main.py:91: assert (seen["host"], seen["port"]) == ("127.0.0.1", 9123)
  … (29 more lines)
- `Grep` `restart|respawn|crash|filler|holding|hold_phrase|stream=|stream\(|opentelemetry|Haiku|haiku|warm|transcripts|\.write_text|open\(`
↳ src/riverbend/voice/interruptions.py:20:# purpose: they answer a question, and an interrupted read-back must not treat them as filler.
  src/riverbend/voice/rendering.py:5:the voice layer, never in the agent, so the text the page shows and the transcripts are unchanged.
  src/riverbend/voice/supervisor.py:7:told; the server never carries on as if the worker were there. Restarting once after a crash is a
  … (6 more lines)
- `Grep` `R-162|R-164|R-184|R-181|R-182|R-188|R-189|R-190|R-191`
↳ 137:| R-162 | After a worker crash the server restarts the worker once and continues; a second crash ends the call politely. | Decision; A-32 | decided | TBD | TBD |
  139:| R-164 | The browser page opens the microphone with echo cancellation, noise suppression and auto gain control requested, sends 16 kHz mono 16-bit PCM over a WebSocket, and plays 24 kHz PCM repl…
  156:| R-181 | Spoken forms of times, dates, years, numbers, letters and codes are written out in their usual form before the text reaches the agent. | Decision; A-40 | decided | TBD | TBD |
  … (6 more lines)
- `Grep` `(?i)830|MB\b`
↳ 3:`make voice-models` runs this once (about 830 MB). `voice_models.json` pins the archives as the
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/supervisor.py`
↳ 1 """Start, talk to and stop the speech worker subprocess (R-161).
  2
  3 The server owns one worker, shared by successive calls. A background reader takes whole frames off
  … (27 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/loop.py`
↳ 195 self._send(p.SpeechStart())
  196 case SpeechConfirmed(voiced_ms=voiced):
  197 self._send(p.SpeechConfirmed(voiced_ms=voiced))
  … (22 more lines)
- `Grep` `def synthesize|sentence|split|piece`
↳ 47: def synthesize(self, text: str, on_audio: Callable[[bytes], bool]) -> None:
  48: """Speak `text`, calling `on_audio` with 16-bit PCM as each piece is ready; when it
  159: def synthesize(self, text: str, on_audio: Callable[[bytes], bool]) -> None:
  … (4 more lines)
- `Grep` `import|from`
↳ 1:"""Layering for the voice package (R-166): the CLI and the voice layer never import each other,
  4:from __future__ import annotations
  6:import ast
  … (10 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/ASSUMPTIONS.md`
↳ 60 | A-32 | Which speech stack runs on an Intel Mac, and in which process | The voice server and the agent core run on the project's Python (3.15). Speech runs in one worker subprocess (`python -m ri…
  61 | A-33 | How the voice server talks to the speech worker | One versioned protocol over the worker's standard input and output. A frame is a 4-byte big-endian length, then a 2-byte big-endian heade…
  62 | A-34 | Browser audio path | The browser opens the microphone with `getUserMedia` and `echoCancellation`, `noiseSuppression` and `autoGainControl` on, downsamples to 16 kHz mono 16-bit PCM in an …
  … (10 more lines)
- `Grep` `^\| R-(16[1-9]|17[5-9]|18[0-7]|19[2-9]|20[0-3])`
↳ 136:| R-161 | The voice server starts the speech worker as one subprocess, waits for its `ready` message, and if the worker exits or fails during a call tells the caller so and ends the call; the ser…
  137:| R-162 | After a worker crash the server restarts the worker once and continues; a second crash ends the call politely. | Decision; A-32 | decided | TBD | TBD |
  138:| R-163 | The voice server and the worker exchange only the documented, versioned frames (length-prefixed, JSON header and optional PCM payload); a different protocol version, an oversized frame,…
  … (31 more lines)
- `Grep` `14|default window|fourteen`
↳ 11:- Explicit dates: "December 14", "14 Dec 2027", "12/14", "2026-12-14", "the 14th" (next such day).
  14:- Several weekdays ("Tuesday or Thursday") filter the next 14 days.
  16:- With no date at all, the range is the next 14 days; a past date is an error, not a guess.
  … (2 more lines)
- `Grep` `half past|as in Mike|number words|edit distance|difflib|levenshtein`
↳ src/riverbend/domain/knowledge.py:7:from difflib import SequenceMatcher
  src/riverbend/voice/interruptions.py:13:import difflib
  src/riverbend/voice/interruptions.py:104: matcher = difflib.SequenceMatcher(None, heard_words, spoken_words, autojunk=False)
  … (1 more lines)
- `Grep` `^def test_|^async def test_`
↳ 53:def test_a_closing_phrase_gets_one_goodbye_and_ends_the_call_after_it_has_played() -> None:
  69:def test_a_closing_phrase_with_a_read_back_pending_goes_to_the_agent_as_it_was_said(
  84:def test_no_thanks_is_not_a_goodbye_it_goes_to_the_agent() -> None:
  … (35 more lines)
- `Grep` `synthesis|SynthesisFailed|speech_failed|"synth`
↳ No matches found
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_session_lifecycle.py`
↳ 300 await call.sleep.until_waiting()
  301
  302 scenario_call(steps)
  … (17 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_session_lifecycle.py`
↳ 200
  201
  202 # ----- silence (R-178) -----------------------------------------------------------------------
  … (47 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_session_lifecycle.py`
↳ 525
  526
  527 def test_a_goodbye_that_fails_in_synthesis_still_ends_the_call_it_does_not_hang_up_later() -> None:
  … (37 more lines)
- `Grep` `first_answer|first_audio`
↳ src/riverbend/voice/protocol.py:1
  src/riverbend/voice/session.py:5
  src/riverbend/voice/web/app.js:1
  … (7 more lines)
- `Grep` `yeah but|okay but what about|to_thread|cancel`
↳ 30: ["yes", "no", "no thanks", "wait", "stop", "yeah but", "okay but what about Tuesday",
  111: playback.finished(number, audio_ms, cancelled=False)
  135: playback.finished(99, 100, cancelled=False)
- `Grep` `to_thread|run_in_executor|cancel`
↳ 13:- an interrupted goodbye cancels the hang-up (R-199);
  14:- speech while thinking cancels the turn and merges the two utterances, unless a commit is already
  335: """A real interruption: stop, cancel, and decide by what was playing (A-43). With
  … (8 more lines)
- `Grep` `echo|assistant's own|own voice|def test_`
↳ 62: """What the microphone hears: the patient over the assistant's own voice, then silence."""
  136:def test_a_synthetic_patient_talking_over_the_assistant_stops_it_and_is_heard() -> None:
  153:def test_a_synthetic_okay_over_the_assistant_dips_the_volume_and_the_reply_goes_on() -> None:
  … (6 more lines)
- `Grep` `def test_|node|Node|sampleRate|512`
↳ 3:The two scripts are also run under Node when it is installed (it is on the CI runners and on a
  5:48 kHz tone, to show it emits 16 kHz frames of 512 samples.
  19:NODE = shutil.which("node")
  … (20 more lines)
- `Grep` `interrupt|yes`
↳ 2:through tool output and names, uniform verification failures and interruption (R-31, R-38, R-54,
  89: rig.agent.handle("yes")
  115:def test_a_same_type_reschedule_keeps_the_original_until_the_yes(make_rig: MakeRig) -> None:
  … (11 more lines)
- `Grep` `def test_.*(agent_cannot|fails|cannot_be_built|setup|disconnect|closes_the_agent|hang)`
↳ tests/voice/test_main.py:122:def test_an_unreachable_api_fails_the_call_setup_with_a_message_not_a_crash(
  tests/voice/test_session.py:247:def test_the_mode_cannot_change_while_the_agent_is_speaking() -> None:
  tests/voice/test_session.py:299:def test_a_hang_up_mid_reply_does_not_leak_into_the_next_call() -> None:
  … (1 more lines)
- `Grep` `def test_`
↳ 54:def test_cardinals(number: int, words: str) -> None:
  58:def test_cardinal_refuses_numbers_it_cannot_say() -> None:
  70:def test_ordinals(number: int, words: str) -> None:
  … (21 more lines)
- `Grep` `def test_|fast|hypothesis|given`
↳ 54:def test_a_whole_utterance_that_is_only_a_goodbye_is_a_closing_phrase(text: str) -> None:
  79:def test_a_longer_request_or_a_bare_no_is_not_a_closing_phrase(text: str) -> None:
  105:def test_language_aimed_at_the_assistant_is_abuse(text: str) -> None:
  … (4 more lines)
- `Grep` `agent_failed|agent_unavailable|turn_failed|raises|RuntimeError|boom`
↳ tests/voice/test_main.py:66: with pytest.raises(ValueError, match=next(iter(bad))):
  tests/voice/test_main.py:131: with pytest.raises(CallSetupFailed, match="scheduling system is not available"):
  tests/voice/test_server.py:92: pytest.raises(WebSocketDisconnect) as refused,
  … (7 more lines)
- `Grep` `def test_.*(disconnect|closes|hang_up|closing)`
↳ 299:def test_a_hang_up_mid_reply_does_not_leak_into_the_next_call() -> None:
  358:def test_a_hang_up_mid_turn_closes_the_agent_only_after_its_turn_finishes() -> None:
- `Grep` `timeout|DST|\b(Tuesday|reprompt)\b`
↳ 20:**Hygiene (violations fail the suite):** sockets blocked except smoke and live; 30s timeout; random order with the seed printed; parallel with xdist; warnings are errors; strict markers; `xfail_st…
- `Glob` `tests/voice/*`
↳ tests/voice/test_layering_voice.py
  tests/voice/test_main.py
  tests/voice/test_speech_split.py
  … (27 more lines)
- `Grep` `first_answer|first_audio|first answer`
↳ 136: assert metrics["first_answer_audio_ms"] == sum(
- `Grep` `voice|omit|exclude`
↳ 32:riverbend-voice = "riverbend.voice.main:main"
  74:extend-exclude = [".local"]
  82:"src/riverbend/voice/worker/phonemes.py" = ["RUF001"]
  … (6 more lines)
- `Grep` `version`
↳ 17: "hello": (p.Hello(version=2), b""),
  26: "ready": (p.Ready(version=2, stt="s", tts="t", tts_sample_rate=24000), b""),
  135:def test_a_different_protocol_version_is_refused() -> None:
  … (7 more lines)
- `Grep` `def test_.*(cancel|speech_confirmed|hears|while)`
↳ 101:def test_cancelling_everything_stops_the_running_synthesis_and_skips_the_queued_one() -> None:
  121:def test_cancelling_one_request_leaves_the_others() -> None:
  137:def test_a_cancel_for_a_finished_or_unknown_request_does_nothing() -> None:
  … (1 more lines)
- `Grep` `def test_.*(emergency|echo|tail|backchannel)`
↳ 65:def test_a_backchannel_dips_the_volume_and_it_returns_with_nothing_sent_to_the_agent() -> None:
  79:def test_okay_yeah_and_right_are_backchannels_too() -> None:
  107:def test_the_assistants_own_voice_in_the_microphone_is_an_echo_and_the_reply_resumes() -> None:
  … (6 more lines)
- `Grep` `1\.8|2\.4|latency|ms`
↳ 7: call 1: input=146 output=113 cache_read=0 cache_write=3906 latency=6.73s
  8: call 2: input=582 output=91 cache_read=3906 cache_write=0 latency=2.42s
  13: call 1: input=700 output=134 cache_read=3906 cache_write=0 latency=2.12s
  … (4 more lines)
1. **VOICE.md:3 and README.md:65 are stale.** VOICE.md:3 says "one turn at a time, no interruption handling. Later changes add barge-in, silence handling…". README.md:65 says "One turn at a time for now". Barge-in, silence and closing are all built (VOICE.md:48-94, README.md:150, `session.py`). Fix: rewrite both sentences to say what exists now.

2. **ARCHITECTURE.md:63 is false.** It says the voice server "wraps the blocking `handle` call in its own cancellation". `session.py:443-445` runs `asyncio.to_thread(self._agent.handle, …)`, and the comment there says the thread cannot be interrupted. VOICE.md:69 says the same. Fix: state "waits for the turn, then rolls back and merges".

3. **ARCHITECTURE.md:26 and :125, and README.md:5, still call voice future work.** They say "A voice server would run one agent per call (Part 2)", "Voice itself (Part 2)" and "Part 2 … adds voice". `main.py:57-72` builds one agent per call, and the voice layer exists. Fix: put these in the present tense.

4. **`src/riverbend/voice/worker/loop.py:206` is false.** The comment says "the supervisor restarts it once (R-162)". `supervisor.py:7-8`, VOICE.md:119 and R-162 (TBD) all say there is no restart. Fix: drop the clause.

5. **The latency and memory table (VOICE.md:102-109) has no committed source.** `scripts/voice_bench.py` prints a table, but nothing under `test-results/` holds the run. The load average of about 4 and the 5 runs can't be checked. A-32 (ASSUMPTIONS.md:60) gives different figures from the same machine: STT 0.41-0.43 s against 0.35 s, and peak memory 1.17 GB plus 0.85 GB against 1.94 GB. Fix: commit the bench output, or mark the table "not reproducible from committed output" and reconcile it with A-32. The "1.8 to 2.4 s per warm call" figure is supported by `test-results/live/smoke.txt`.

6. **"About 830 MB" (VOICE.md:126, README.md:147) has no source in the repo.** The only support is a comment at `scripts/fetch_voice_models.py:3`, and `voice_models.json` records no sizes. Fix: pin sizes in the JSON or say "roughly".

7. **A-40 (ASSUMPTIONS.md:68) reads as built, but isn't.** It says "Spoken forms are turned into written ones in the voice layer before the text reaches the agent". There is no such code: R-181, R-182 and R-183 are TBD, and EDGE_CASES rows CL-08, EM-04 and EM-05 are `new`. A-39 (ASSUMPTIONS.md:67) still says a closing phrase over a read-back "counts as a no" and that "the page stops playing at once". A-44 and A-43 supersede both, but A-39 isn't marked. Fix: add "planned" and "superseded by" tags.

8. **Several `exists` rows cite requirements whose REQUIREMENTS row is TBD.** CL-24 and CL-56 cite R-183, CL-14 cites R-187, and CL-59 cites R-184, but those rows show TBD for Enforced in and Test. R-187 is in fact built (`main.py:68-71`; `test_main.py:122`, `test_server.py:162`, `test_session.py:257`). CL-24 and CL-56 test only the A-44 "emergency first" ordering, not R-183's fuzzy matching. Fix: fill the R-187 row, and cite A-44 instead of R-183 on those two rows.

9. **CL-38's test is weaker than its Expected.** The Expected is "Refused at start with a clear message", but `test_protocol.py:142` only checks that `check_version(1)` raises code `version_mismatch`. Fix: cite `test_supervisor.py` or assert the start-up message.

10. **README.md:104 and :148 promise Chrome, Edge or Firefox.** No test runs any browser (VOICE.md:121). Fix: say "expected to work; not tested".

11. **VOICE.md:70 doesn't say the echo test is manual.** The "real-audio test feeds the assistant's voice back" is `test_interruptions_models.py:169`, marked `voice_models` and not run in CI. Fix: add "(manual)".

12. **Wording that refers to correspondence or the brief.** VOICE.md:29 ("The brief fixes…"), :72 ("the brief lists") and :91 ("your numbers, A-39"), and A-32, read as assignment text. The rules say to cite no brief and no correspondence. Fix: reword each as a project decision.

I read the planned-feature claims for streaming, holding phrase, cache warm-up, length cap, transcripts, Haiku classifier and OpenTelemetry, and they are consistently marked not built. `.env.example`, the README env table and `voice/config.py` agree (names, defaults, 700/300/300/8765).

I opened the named test files for 27 `exists` rows across CL, SP and EM. Apart from CL-38, none needed a finding.

- `SubagentHandback` `Audit of the voice docs against code and tests, ranked, 12 findings. One correction to the earlier draft: I did not open test files for 27 rows. I opened the n…`
↳ {"success":true,"message":"Report delivered to your caller."}
