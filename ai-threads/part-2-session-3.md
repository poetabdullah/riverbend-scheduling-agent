# Part 2, session 3: QA review voice skeleton

- Log: a subagent of the main session (qa-reviewer), converted from its own log
- First entry 2026-12-09 13:57 UTC; last entry 2026-12-09 14:00 UTC


## User — 2026-12-09 13:57 UTC

> QA-review the change on branch feature/019-voice-walking-skeleton in ~/Desktop/Coding/riverbend-scheduling-agent (compare with main: `git diff main...HEAD --stat` is not available to you, so read the files). Check rows R-161 to R-168 in docs/REQUIREMENTS.md: that each one's Enforced-in file really enforces it and that each named Test file really tests it (src/riverbend/voice/**, scripts/fetch_voice_models.py, tests/voice/**, tests/unit/test_fetch_voice_models.py). Also look for boundary cases not tested, flaky or timing-dependent tests (tests/voice uses a real fake-worker subprocess and asyncio sleeps), and claims in docs/VOICE.md that the code or tests do not show. R-162 is intentionally TBD. The change is a half-duplex walking skeleton; barge-in, silence handling and holding phrases are out of scope. Report at most 7 blocker/major findings with file:line and a concrete scenario.


## Assistant — 2026-12-09 13:57 UTC

- `Grep` `R-16[1-8]`
↳ 136:| R-161 | The voice server starts the speech worker as one subprocess, waits for its `ready` message, and if the worker exits or fails during a call tells the caller so and ends the call; the ser…
  137:| R-162 | After a worker crash the server restarts the worker once and continues; a second crash ends the call politely. | Decision; A-32 | decided | TBD | TBD |
  138:| R-163 | The voice server and the worker exchange only the documented, versioned frames (length-prefixed, JSON header and optional PCM payload); a different protocol version, an oversized frame,…
  … (5 more lines)
- `Glob` `{src/riverbend/voice/**,tests/voice/**,scripts/fetch_voice_models.py,tests/unit/test_fetch_voice_models.py,docs/VOICE.md}`
↳ src/riverbend/voice/__init__.py
  src/riverbend/voice/errors.py
  src/riverbend/voice/protocol.py
  … (58 more lines)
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
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/supervisor.py`
↳ 1 """Start, talk to and stop the speech worker subprocess (R-161).
  2
  3 The server owns one worker. A failure to start, a silent worker, a worker that exits, or a broken
  … (119 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/session.py`
↳ 1 """One phone-style call: the browser, the speech worker and the agent core, joined (R-166).
  2
  3 State machine: LISTENING (microphone frames go to the worker) -> THINKING (a transcript arrived;
  … (197 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/server.py`
↳ 1 """The voice server: one page, one WebSocket, one call at a time (R-164, R-167).
  2
  3 Binds to 127.0.0.1 and refuses a WebSocket whose Origin is not this server's own host. The worker
  … (157 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/protocol.py`
↳ 1 """The speech-worker protocol, version 1 (A-33, R-163). One codec, used by both sides.
  2
  3 A frame is a 4-byte big-endian length N, then N bytes of body. The body is a 2-byte big-endian
  … (210 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/VOICE.md`
↳ 1 # Voice
  2
  3 The same agent core, spoken to in a browser. This file states only what the code and tests show. It is the **walking skeleton** ([019]): one turn at a time, no interruption handling. Later changes …
  … (71 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_supervisor.py`
↳ 1 """Starting, talking to and stopping the worker subprocess (R-161)."""
  2
  3 from __future__ import annotations
  … (88 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_session.py`
↳ 1 """One call: browser, worker and agent joined (R-165, R-166, R-167). Real fake-worker subprocess."""
  2
  3 from __future__ import annotations
  … (239 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_server.py`
↳ 1 """The voice server: the page, the origin check and a whole call over a WebSocket (R-164, R-167)."""
  2
  3 from __future__ import annotations
  … (135 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_protocol.py`
↳ 1 """The worker protocol (A-33, R-163): golden frames pin the bytes; bad input is refused."""
  2
  3 from __future__ import annotations
  … (127 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/fake_worker.py`
↳ 1 """A stand-in speech worker that speaks the real protocol with fake engines.
  2
  3 Run as a subprocess by the supervisor, session and server tests. Behaviour by environment:
  … (56 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/conftest.py`
↳ 1 """Voice test rig: a fake worker subprocess that speaks the real protocol, and a fake browser."""
  2
  3 from __future__ import annotations
  … (70 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/fakes.py`
↳ 1 """Fake speech engines and audio frames: deterministic, no models, no audio device."""
  2
  3 from __future__ import annotations
  … (56 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/main.py`
↳ 1 """`riverbend-voice`: start the voice server and the speech worker with one command (R-161)."""
  2
  3 from __future__ import annotations
  … (101 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_main.py`
↳ 1 """`riverbend-voice` wiring: settings, the worker's environment, the shared agent core (R-166)."""
  2
  3 from __future__ import annotations
  … (113 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/loop.py`
↳ 1 """The worker's message loop: protocol frames in, speech events and audio out (A-33, R-165).
  2
  3 Single-threaded on purpose: the skeleton is half-duplex, so nothing needs to be heard while a
  … (184 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/turns.py`
↳ 1 """When does a spoken turn start and end? A small state machine over voice-activity flags.
  2
  3 Automatic mode (A-35, R-165): a turn starts at the first speech frame (a short pre-roll is kept so
  … (122 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_worker_loop.py`
↳ 1 """The worker's message loop with fake engines over in-memory streams (R-163, R-165)."""
  2
  3 from __future__ import annotations
  … (199 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_turns.py`
↳ 1 """Turn detection (A-35, R-165): silence ends a turn, clicks are dropped, push to talk skips VAD."""
  2
  3 from __future__ import annotations
  … (117 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_web.py`
↳ 1 """The browser page asks for echo cancellation and sends the right audio (R-164)."""
  2
  3 from __future__ import annotations
  … (44 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/web/app.js`
↳ 1 // The browser side of a call (A-34): microphone out, speech in, a log, and push to talk.
  2 const $ = (id) => document.getElementById(id);
  3 const callButton = $("call");
  … (142 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/scripts/fetch_voice_models.py`
↳ 1 """Download the speech models into the models folder, checking each against a pinned SHA-256.
  2
  3 `make voice-models` runs this once (about 830 MB). `voice_models.json` pins the archives as the
  … (100 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/unit/test_fetch_voice_models.py`
↳ 1 """The model downloader checks every archive against a pinned SHA-256 and unpacks safely (R-168)."""
  2
  3 from __future__ import annotations
  … (114 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/engines.py`
↳ 1 """The three speech engines behind small interfaces, and their sherpa-onnx implementations.
  2
  3 sherpa-onnx bundles its own runtime, so it installs on an Intel Mac where `onnxruntime` and
  … (169 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_layering_voice.py`
↳ 1 """Layering for the voice package (R-166): the CLI and the voice layer never import each other,
  2 the worker knows nothing of the agent or the API, and only one file touches sherpa-onnx."""
  3
  … (58 more lines)
- `Grep` `factory|Agent\(|pending_ttl_minutes|http_client`
↳ 14:from riverbend.agent.factory import (
  16: http_client,
  18: pending_ttl_minutes,
  … (4 more lines)
- `Glob` `scripts/voice_models.json`
↳ scripts/voice_models.json
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/web/capture-worklet.js`
↳ 1 // Runs in the audio thread: turns the microphone into 16 kHz mono 16-bit PCM frames of 512
  2 // samples (32 ms), the size the voice activity detector scores (A-34, R-164).
  3 const TARGET_RATE = 16000;
  … (39 more lines)
- `Grep` `voice|omit|exclude|fail_under|markers|voice_models`
↳ 29:riverbend-voice = "riverbend.voice.main:main"
  71:extend-exclude = [".local"]
  93:# (voice/worker/engines.py), behind interfaces that are typed.
  … (7 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_engines_models.py`
↳ 1 """The real speech engines and the real worker process, on the downloaded models (R-168).
  2
  3 Manual: `make voice-models-test` (needs `make voice-models` first). These prove the integration on
  … (152 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/scripts/voice_models.json`
↳ 1 [
  2 {
  3 "name": "silero_vad.onnx",
  … (18 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/pyproject.toml`
↳ 84 plugins = ["pydantic.mypy"]
  85 explicit_package_bases = true
  86
  … (52 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/__main__.py`
↳ 1 """`python -m riverbend.voice.worker`: speak the worker protocol on stdin and stdout (A-33)."""
  2
  3 from __future__ import annotations
  … (42 more lines)
- `Grep` `node |--check|syntax`
↳ .pre-commit-config.yaml:11: entry: uv run ruff format --check
  .pre-commit-config.yaml:32: entry: uv lock --check
  Makefile:14: uv run ruff format --check .
  … (3 more lines)
- `Grep` `voice-bench|voice_bench|voice-models|first_answer|0\.52|1\.94`
↳ Makefile:3:.PHONY: voice voice-models voice-models-test voice-bench demo demo-api record-cassettes transcripts recorded-summary live-all smoke-live chat run-api hygiene setup fmt lint format-check ty…
  Makefile:38:voice-models: ## download the speech models once (about 830 MB, each checked against a pinned SHA-256)
  Makefile:41:voice: ## talk to the agent by voice in the browser (needs ANTHROPIC_API_KEY and `make voice-models`)
  … (13 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/errors.py`
↳ 1 """Voice-layer errors: one hierarchy, a stable string code on each (engineering rules)."""
  2
  3 from __future__ import annotations
  … (25 more lines)
- `Grep` `check_version|\.version`
↳ src/riverbend/voice/protocol.py:208:def check_version(version: int) -> None:
  src/riverbend/voice/worker/loop.py:84: p.check_version(message.version)
- `Glob` `test-results/**/*voice*`
↳ No files found
- `Grep` `R-16[1-8]|voice`
↳ No matches found
  
  Found 0 total occurrences across 0 files.
- `SubagentHandback` `Static read only: I had no shell, so I ran nothing. Where a finding says "by reading", it is a code-path inference to confirm with a test. 1. major | tests/voi…`
↳ {"success":true,"message":"Report delivered to your caller."}
