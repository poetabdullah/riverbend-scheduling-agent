# Part 2, session 6: Map voice layer and TTS number problem

- Log: a subagent of the main session (Explore), converted from its own log
- First entry 2026-12-09 14:48 UTC; last entry 2026-12-09 14:50 UTC


## User — 2026-12-09 14:48 UTC

> Read-only research in ~/Desktop/Coding/riverbend-scheduling-agent. Context: the voice layer is src/riverbend/voice/ (worker/engines.py wraps sherpa-onnx Kokoro TTS 'kokoro-multi-lang-v1_0', Parakeet STT, Silero VAD; session.py is the call state machine; web/app.js is the browser page). A live test found: (a) TTS said 'booked for PM PM' - digits in a time like '12:00 PM' were dropped; (b) no barge-in; (c) the call never ends; (d) 'Please go ahead' was rejected. Investigate and answer with file:line: 1. How is text passed to the Kokoro TTS (engines.py SherpaKokoro.synthesize)? Which lexicon/dict/espeak data does the model dir hold (list files in ~/.cache/riverbend/voice-models/kokoro-multi-lang-v1_0 with sizes; read-only listing)? Look for how sherpa-onnx's Kokoro frontend handles digits and abbreviations: grep the installed package under ~/Desktop/Coding/riverbend-scheduling-agent/.venv/lib/python3.15/site-packages/sherpa_onnx for anything on text normalisation, rule FSTs, 'number', 'oov', 'unknown word' warnings; check whether Kokoro in sherpa needs a per-language lexicon (lexicon-us-en.txt) and what happens to words not in the lexicon (e.g. grep the lexicon for 'pm', 'mst', 'sgpmhb10'). 2. Why 'the call never ends': what happens in session.py/server.py/app.js when the agent says goodbye or the patient says bye (is there any goodbye detection or hang-up path from the server side?). 3. What exists for: mic permission denied, network drop, worker crash, TTS failure fallback, API down (which behaviours and tests exist now). 4. Where would barge-in hook in: what the browser does with audio it already scheduled, what message types exist. 5. The pipeline tests in tests/voice: list file names and what each covers (one line each). 6. Is there any existing way to synthesize speech to a WAV in tests (tests/voice/test_engines_models.py) and noise-adding? Report compactly (max ~70 lines). You may run read-only commands (ls, grep, cat, head) and small read-only python snippets using the project venv ONLY to inspect text (e.g. grep the lexicon file); do not synthesize audio or edit anything.


## Assistant — 2026-12-09 14:48 UTC

- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; ls -la ~/.cache/riverbend/voice-models/kokoro-multi-lang-v1_0; find src/riverbend/voice tests/voice -t…`
↳ total 743408
  drwxr-xr-x@ 15 dev staff 480 Oct 26 14:07 .
  drwxr-xr-x@ 5 dev staff 160 Dec 9 18:32 ..
  … (47 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; cat -n src/riverbend/voice/worker/engines.py`
↳ 1 """The three speech engines behind small interfaces, and their sherpa-onnx implementations.
  2
  3 sherpa-onnx bundles its own runtime, so it installs on an Intel Mac where `onnxruntime` and
  … (168 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; cat -n src/riverbend/voice/session.py; cat -n src/riverbend/voice/web/app.js`
↳ 1 """One phone-style call: the browser, the speech worker and the agent core, joined (R-166).
  2
  3 State machine: LISTENING (microphone frames go to the worker) -> THINKING (a transcript arrived;
  … (373 more lines)
- `Bash` `cd ~/.cache/riverbend/voice-models/kokoro-multi-lang-v1_0; ls dict | head -20; grep -n -i -E '^(pm|am|mst|sgpmhb10|p\.m\.|noon|twelve|12|12:00) ' lexicon-us-en…`
↳ README.md
  generate_user_dict.py
  hmm_model.utf8
  … (33 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent/.venv/lib/python3.15/site-packages; ls sherpa_onnx* | head -30; grep -rIl -i -E 'oov|unknown word|rule_…`
↳ sherpa_onnx:
  __init__.py
  __main__.py
  … (73 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent/.venv/lib/python3.15/site-packages/sherpa_onnx; ls lib | head; grep -n -i -E 'rule_fsts|rule_fars|lexic…`
↳ _sherpa_onnx.cpython-315-darwin.so
  libonnxruntime.dylib
  libsherpa-onnx-c-api.dylib
  … (159 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; cat -n src/riverbend/voice/server.py src/riverbend/voice/speech.py src/riverbend/voice/errors.py; grep…`
↳ 1 """The voice server: one page, one WebSocket, one call at a time (R-164, R-167).
  2
  3 Binds to 127.0.0.1 and refuses a WebSocket whose Origin is not this server's own host. The worker
  … (241 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent/.venv/lib/python3.15/site-packages/sherpa_onnx/lib; strings -a libsherpa-onnx-c-api.dylib _sherpa_onnx.…`
↳ Comma-separated list of rule FAR (FST archive) filenames.
  Comma-separated list of rule FST filenames for inverse text
  If True, for this endpointing rule to apply there must be nonsilence in the
  … (105 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; sed -n 1,80p tests/voice/test_engines_models.py; grep -n -i -E 'def test|wav|noise|synth' tests/voice/…`
↳ """The real speech engines and the real worker process, on the downloaded models (R-168).
  
  Manual: `make voice-models-test` (needs `make voice-models` first). These prove the integration on
  … (87 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; cat -n src/riverbend/voice/protocol.py | sed -n 1,212p | grep -n -E 'class |type|code' | head -50; gre…`
↳ 1: 1 """The speech-worker protocol, version 1 (A-33, R-163). One codec, used by both sides.
  4: 4 header length H, a UTF-8 JSON header of H bytes (its `type` names the message) and an optional
  27: 27 class _Message(BaseModel):
  … (156 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; for f in tests/voice/test_*.py; do echo "== $f"; grep -n -E '^(async )?def test' $f | sed 's/(.*//'; d…`
↳ <persisted-output>
  Output too large (37.4KB). Full output saved to: ~/.claude/projects/-~-Desktop-Coding-riverbend-scheduling-agent/a7a622cd-d2e9-4bdd-926f-da765b7028eb/tool-results/bstvkma0w.txt
  
  … (35 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; for f in session server supervisor worker_loop worker_main turns web; do echo "== $f"; grep -n -E '^(a…`
↳ == session
  90 test_the_call_opens_with_a_spoken_greeting_and_then_listens
  101 test_a_spoken_turn_goes_through_the_agent_and_comes_back_as_speech
  … (218 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; sed -n 100,186p src/riverbend/voice/worker/loop.py; grep -rn -E 'def is_explicit_affirmation|def inter…`
↳ case p.Audio():
  self._hear(payload)
  case p.SetMode(mode=mode):
  … (89 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; sed -n 1,125p src/riverbend/domain/affirmation.py | grep -n -i -E 'please|go ahead|_YES|_FILLER|_OK|re…`
↳ 17: "go ahead",
  20: "please do",
  22:CHANGE_WORDS = frozenset(
  … (36 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; sed -n 5,21p src/riverbend/domain/affirmation.py; sed -n 63,112p src/riverbend/domain/affirmation.py`
↳ from __future__ import annotations
  
  import re
  … (46 more lines)
Findings (read-only). I did not synthesize audio or edit anything.

**1. TTS text path and digits**
- `src/riverbend/voice/worker/engines.py:132-162`. The text goes unchanged to `self._tts.generate(text, sid=3, speed=1.0, callback=piece)` (line 160).
  - There is no normalisation in this file. `src/riverbend/voice/speech.py:1-12` only splits sentences with a regex. Its docstring says "Rendering for the ear (codes, dates) comes later".
  - The config passes `lexicon-us-en.txt`, `data_dir=espeak-ng-data` and `dict_dir=dict` (lines 140-147). It sets no `rule_fsts` and no `rule_fars`. `OfflineTtsConfig` is built with only `model=` (line 149).
- Model dir `~/.cache/riverbend/voice-models/kokoro-multi-lang-v1_0` (sizes in bytes):
  - `model.onnx` 325,560,556
  - `voices.bin` 28,200,960
  - `lexicon-us-en.txt` 5,956,885 (178,401 lines)
  - `lexicon-gb-en.txt` 6,366,635
  - `lexicon-zh.txt` 2,365,182
  - `date-zh.fst` 59,154
  - `number-zh.fst` 64,482
  - `phone-zh.fst` 88,630
  - `tokens.txt` 687
  - `espeak-ng-data/` (122 entries) and `dict/` (jieba and other Chinese data)
  - `README.md`, `LICENSE`
  - The three `.fst` files are Chinese only. Nothing for English numbers is shipped.
- The installed sherpa-onnx is 2.0.3. Its header `.venv/lib/python3.15/site-packages/sherpa_onnx/include/sherpa-onnx/c-api/c-api.h:2326-2349` marks `data_dir` as "Ignored since v2.0.0" (pass pre-phonemized input instead). `dict_dir` is "Unused legacy field". The library strings say "espeak-ng is no longer used. Use lexicon...".
  - So the espeak data and `dict_dir` we pass are dead weight. The only frontend is the lexicon, and the library contains the string `Ignore OOV '%s'`. I take that to mean out-of-lexicon tokens are silently dropped. I could not confirm this without running the model.
- Lexicon checks:
  - `pm` is present (line 150550, `p ˌ i ˈ ɛ m`). `am`, `noon`, `twelve` and `o'clock` are also present.
  - `mst` and `sgpmhb10` are absent.
  - There are zero entries starting with a digit (`grep -c '^[0-9]'` gives 0). So "12", "00" and "10" are not in the lexicon.
- Likely cause of (a): digits are out-of-vocabulary and dropped, while "PM" is voiced. This means "12:00 PM" becomes "PM". If the reply also had the time written elsewhere, you get "PM PM". Codes like `MST...` are dropped or garbled for the same reason.
- Fix direction: normalise text to words before `generate`. For example, "12:00 PM" becomes "twelve p m", or "noon" for 12:00. Spell codes letter by letter. This belongs in `speech.py` ("rendering for the ear"), which `docs/VOICE.md:3` already lists as a later change.
- Another option is to call `generate` with a `rule_fsts` English text-normalisation FST, but none is downloaded.

**2. Why the call never ends**
- There is no goodbye detection anywhere in `src/riverbend/voice`. A grep for goodbye/bye/hang turns up only `server.py:172` (browser hangup) and a comment in `session.py:140`.
- The text CLI has `EXIT_WORDS = {"quit","exit","bye","goodbye"}` at `src/riverbend/cli.py:26` and uses it at line 84. Voice does not reuse it.
- `session.py` states: LISTENING, THINKING, SPEAKING, ENDED. `ENDED` is reached only through `end()` (`session.py:199`).
  - `end()` is called when the agent raises (line 147), from `server.py:148` on `WorkerUnavailable`, and from the `finally` at `server.py:152`.
  - After a reply, `_on_synth_done` sends `reply_done` and the browser answers `playback_done`, which goes back to LISTENING (`session.py:95-98`, `188-191`). The loop never ends by itself.
- `CallAgent` (`session.py:26-30`) is `handle(text) -> str` and `close()`. It has no "call is over" signal, so there is no side channel from the agent to hang up.
- `app.js` has no ended-by-server message. It sends `{type:"hangup"}` and closes the socket only when the user clicks the button (line 129). On `socket.onclose` it calls `endCall` (line 55).
  - Server messages the page handles (`app.js:74-84`): `ready`, `state`, `transcript`, `reply`, `reply_done`, `metrics`, `ignored`, `mode`, `error`. The session's `end(reason)` sends `{"type":"error","code":"ended"}` (`session.py:204`), which the page logs as a plain error.
- Natural hook: detect goodbye (patient text, and/or a reply the agent flags) in `_respond`/`_on_synth_done`. Then speak the reply, wait for `playback_done`, and call `end()`. Add a browser message such as `{"type":"hangup"}`. Note that `end()` cancels tasks and closes the agent, which records `FLOW_ABANDONED` if a flow is unfinished (`orchestrator.py:132-135`).

**3. Failure handling now**
- Mic permission denied: `app.js:35-43` catches `getUserMedia` failure, shows "The microphone could not be opened: <error.name>" and re-enables the button. No test (`test_web.py:53` only checks the mic constraints). Nothing handles the AudioContext being suspended, or `addModule` failing at line 45.
- Network drop or socket close: `socket.onclose = endCall` (`app.js:55`). `server.py:149` catches `WebSocketDisconnect`, then `session.end()` closes the agent. Test: `test_server.py` (server-side hangup in the whole-call test, garbage ignored). There is no reconnect and no browser `onerror` handler.
- Worker crash:
  - `supervisor.py` turns exit, protocol break, silence and a refused version into `WorkerUnavailable`. The session raises it from `pump()`, and `server.py:147-148` ends the call with the message.
  - The worker is not restarted (`docs/VOICE.md:62`).
  - Tests: `test_supervisor.py`, `test_session.py:258` (a worker that dies during the call), `test_server.py:132`. The fake worker has a `crash_on_synth` mode (exit 7).
- TTS failure: the worker catches only `RuntimeError` and `ValueError` and sends `WorkerError(code="tts_failed", id=...)` (`loop.py:168-171`). The session shows an error and goes back to listening once nothing is pending (`session.py:179-186`). There is no text fallback beyond the reply log line. Test: `test_session.py:249`, `test_worker_loop.py:170`.
- STT failure: `stt_failed` is reported (`loop.py:140-143`, test at `test_worker_loop.py:133`). The session only forwards it as an error; the state stays LISTENING.
- API down:
  - At call setup, `main.py:68-71` raises `CallSetupFailed`, the server sends an error and closes the socket (`server.py:134-137`). Tests: `test_main.py:122`, `test_server.py:173`.
  - Mid-call, any agent exception ends the call with "Something went wrong on our side. Please call again." (`session.py:145-147`). Tests: `test_session.py:234`, `test_server.py:159`.
  - The core already retries a 5xx commit once with the same idempotency key (`docs/ARCHITECTURE.md:52`).

**4. Barge-in hook points**
- Browser: `play()` (`app.js:95-108`) creates one `AudioBufferSourceNode` per chunk and schedules it with `piece.start(playHead)`. It keeps only `lastSource` and `playHead`, so there is no list of scheduled sources and nothing to stop.
  - To cancel, keep an array of sources, call `.stop()` on each, set `playHead = 0` and `replyDone = false`, then send a `barge_in` message.
  - `whenPlaybackEnds` fires `playback_done` only when `replyDone` is true.
  - The page cannot detect speech by itself. It has `capture-worklet.js`, which only frames and sends mic audio.
- Server: while SPEAKING or THINKING, mic frames are dropped (`session.py:78-81`). Barge-in needs mic frames to reach the VAD while speaking. Echo cancellation is already on (`app.js:36`).
- Worker:
  - The worker loop is single-threaded and synchronous. `_speak` blocks in `synthesize`, so it reads no input (including Audio or Reset) until the sentence finishes (`loop.py:158-180`).
  - The TTS callback in `engines.py:154-158` returns 1 ("keep going"); returning 0 would stop generation. That is the cancel hook, but it needs a cancel flag set from another thread.
  - Queued `Synthesize` messages already written to the pipe cannot be cancelled. The session drops audio for ids not in `_pending` (`session.py:115`), so clearing `_pending` effectively mutes stale output. `docs/VOICE.md:62` notes the worker still finishes queued sentences.
- Message types:
  - Browser to server JSON: `mode`, `ptt`, `playback_done`, `hangup`. Mic audio is binary.
  - Server to browser: see section 2. Server to worker: `hello`, `audio`, `mode`, `ptt`, `reset`, `synthesize`, `shutdown`. Worker to server: `ready`, `speech_start`, `transcript`, `turn_discarded`, `audio_out`, `synth_done`, `error`. All are in `protocol.py`.
  - There is no `cancel` or `barge_in` message in either direction.
- The core side is ready: `Agent.interrupt()` (`src/riverbend/agent/orchestrator.py:124-130`) drops a pending read-back. It is not called from the voice layer yet. `docs/ARCHITECTURE.md:63` and `125` plan it for barge-in.

**(d) "Please go ahead" rejected (outside your six questions, found in passing)**
- `src/riverbend/domain/affirmation.py:9-20`: `ALLOWED_PHRASES` starts with yes, go ahead and so on, and `_split_leading_phrases` (line 69) only matches phrases at the start of the text.
- "please go ahead" starts with "please", which is not in `ALLOWED_PHRASES`. `FILLER` (line 51) includes "please", but filler is only allowed after a leading phrase (`is_explicit_affirmation`, lines 83-95). So `count == 0` and it returns False.
- Fix: strip leading filler words before matching, or add "please go ahead" and "yes please" patterns.

**5. `tests/voice` files, one line each**
- `conftest.py`: shared fixtures and the `run` helper. `fakes.py`: fake VAD, STT and TTS, plus `silence_frame`. `fake_worker.py`: stand-in worker process with env-driven failure modes. `golden_frames.json`: golden protocol frames.
- `test_protocol.py`: frame codec, golden frames, size limits, version check.
- `test_turns.py`: the turn detector, covering endpointing, pre-roll, minimum and maximum length, push-to-talk and mode switching.
- `test_worker_loop.py`: the worker loop against fakes (hello/ready, transcripts, discard, STT/TTS errors, shutdown, framing).
- `test_worker_main.py`: the worker entry point (missing models exit code, config thresholds).
- `test_supervisor.py`: starting, stopping and failure modes of the worker process.
- `test_session.py` (17 tests): the state machine, half-duplex mic dropping, error and hang-up paths.
- `test_server.py`: the WebSocket server, covering origin checks, busy line, garbage input, worker death and agent failure.
- `test_main.py`: settings, worker environment and the call setup failure.
- `test_web.py`: static checks of the page, CSP, mic constraints, JS validity and the worklet resample (tone to 512-sample frames).
- `test_layering_voice.py`: import-layering rules.
- `test_engines_models.py`: real models, marked `voice_models`, run manually with `make voice-models-test`.

**6. WAV synthesis and noise in tests**
- There is no WAV file I/O and no noise injection anywhere. A grep for `noise|.wav|wave|randn|rng` finds only the `noiseSuppression` check in `test_web.py:53`.
- Synthesis in tests is in memory, in `tests/voice/test_engines_models.py:46-48`:
  - `speak(tts, text)` calls `tts.synthesize(text, pieces.append)`, joins the pieces and runs them through `to_16k` (lines 38-43).
  - `to_16k` is a naive linear interpolation from 24 kHz to 16 kHz, giving 16-bit little-endian PCM. It is the base for a "caller says X" helper.
  - `tests/voice/fakes.py` has `silence_frame()`.
- Example uses:
  - Lines 51-64: Kokoro output, then Parakeet, then the VAD.
  - Lines 103-154: the whole call over the websocket with the real worker, where the synthesized question plus `silence_frame()*30` is sent as 1024-byte chunks.
- Adding noise would be a small numpy helper over the int16 samples. Add it alongside `speak`.
