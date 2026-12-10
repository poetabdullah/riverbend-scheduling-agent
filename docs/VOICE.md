# Voice

The same agent core, spoken to in a browser. This file states only what the code and tests show. It is the **walking skeleton** ([019]): one turn at a time, no interruption handling. Later changes add barge-in, silence handling, holding phrases and spoken forms of codes and dates, and extend this file.

## What exists
```
 browser page                       voice server (Python 3.15)                 speech worker (subprocess)
 getUserMedia (echo cancel,   WS    session: listening -> thinking -> speaking   VAD (Silero) + turn rule
 noise suppress, auto gain) -------> frames in; agent.handle in a thread   pipe  STT (Parakeet 0.6B v2 int8)
 16 kHz mono PCM, 32 ms      <------- transcript, reply, 24 kHz speech  <-------> TTS (Kokoro v1.0 fp32)
 plays 24 kHz PCM                    the same Agent.handle as the text CLI        sherpa-onnx, no network
```
- `src/riverbend/voice/` is the interface layer, beside `cli.py`; neither imports the other (`tests/voice/test_layering_voice.py`). The agent core, the API and the rules are shared: a spoken turn calls `Agent.handle` exactly like a typed line (R-166, `tests/voice/test_main.py`).
- `riverbend-voice` (`make voice`) starts the server and spawns the worker (R-161). The worker gets a minimal environment and never the API key (`worker_environment`).
- The server listens on 127.0.0.1 and refuses a WebSocket whose `Origin` is not its own host (R-202).

## Providers (all local except Claude)
| Job | What | Notes |
|---|---|---|
| Voice activity | Silero VAD through sherpa-onnx | One 32 ms frame at a time |
| Speech to text | NVIDIA Parakeet TDT 0.6B v2, int8, through sherpa-onnx | Offline (whole utterance), English |
| Text to speech | Kokoro multi-lang v1.0, fp32, speaker `af_heart`, through sherpa-onnx | Streams a piece per sentence |
| Pronunciation | espeak-ng through `espeakng-loader` | Phonemes for any word the lexicon lacks; GPL-3.0, loaded at run time |
| Language model | Claude, through the existing agent core | The only hosted model |

Models come from `make voice-models`, which checks each archive against a SHA-256 pinned in `scripts/voice_models.json` (R-168). The worker imports no network library (`tests/voice/test_layering_voice.py`), so no audio can leave the machine from it.

## Why one interpreter and a worker subprocess (A-32)
The brief fixes local open-source speech models, one process and a worker. On this machine (2019 Intel Mac, no Apple silicon, no NVIDIA) wheels decide what can run:
- `onnxruntime` 1.24 and later has no macOS x86_64 wheel; 1.23.2 is the last and covers Python 3.10 to 3.13 only. `torch` stops at 2.2.2 on Intel macOS. Pipecat 1.18 requires `onnxruntime>=1.24.3`; Pipecat 0.0.108 installs only on 3.13 or earlier. Smart Turn v3 runs through `onnxruntime`, so it cannot run on 3.14 or 3.15 here.
- `sherpa-onnx` 2.0.3 ships Intel-macOS wheels for 3.14 and 3.15 and bundles its own runtime, so VAD, recognition and synthesis run on the project's Python. Version 2.0.4 has none; `pyproject.toml` pins 2.0.3 and declares the Intel-macOS environment so a relock cannot drift.
- Pipecat is not used. The frame loop is a small state machine (`voice/turns.py`, `voice/session.py`).
- A worker subprocess is kept: inference stays off the server's event loop, a crash is contained, and the protocol is the seam where a Smart Turn sidecar on Python 3.13 could be added later.

**Correction.** My first feasibility table said `sherpa-onnx` had no 3.14 or 3.15 wheel for Intel macOS, which led to a plan for a second, Python 3.13 interpreter. That was wrong (I had read the file list of 2.0.4). It was re-checked on 9 December 2026, the 3.13 plan was dropped, and A-32 records the revised decision.

## The worker protocol (A-33, R-163)
Length-prefixed frames over the worker's standard input and output: a JSON header (`type` plus fields) and an optional PCM payload, version 1; the worker refuses a `hello` with another version and the server refuses a `ready` with another version. The messages are documented in the `voice/protocol.py` docstring and pinned by `tests/voice/golden_frames.json`, which was built with `struct` and `json` separately from the encoder and is checked in both directions. The worker's real stdout is moved to a private descriptor, so a library that prints cannot corrupt the stream. A fake worker (`tests/voice/fake_worker.py`) speaks the same protocol, so the server tests run with no models and no audio device.

## What is said aloud (A-41, A-42, R-185, R-186, R-192, R-193)
The speech engine has no English number handling and silently skips any word its lexicon lacks (its log says `OOV word skipped`): the live test heard "booked for PM PM", and names and many plurals were lost.

1. **Rendering** (`voice/rendering.py`): times, dates, years, phone numbers, the time-zone name, numbers and symbols become words, and a confirmation code or handoff reference is spelled letter by letter with the phonetic alphabet, in groups of four. The page shows the written reply; only the audio is rendered.
2. **Phonemes** (`voice/worker/phonemes.py`): the worker gives the engine phonemes, not text. A word in the engine's own lexicon uses its lexicon phonemes (so known words sound as before); a short list of overrides covers names espeak-ng says wrongly ("Aetna"); every other word, such as "Siobhan", "Nguyen", "José", "openings" or "that's", comes from espeak-ng (called directly through `espeakng-loader`, `voice/worker/espeak.py`), converted to the engine's symbols with misaki's replacements. Letters are spelled only for codes, and as a last resort if espeak-ng returns nothing. If espeak-ng cannot be loaded the worker refuses to start and says so.

What is proved where: CI runs the rendering rules, the phoneme conversion with fakes, the real espeak-ng library on names and plurals (it ships in the wheel), and a check that every word of the seed, every recorded reply and sample sentences gets phonemes. `make voice-models-test` (manual) speaks the same corpus with the real engine and fails if the engine skips a word or if espeak-ng writes a symbol the engine lacks, compares a sentence of lexicon words by phonemes and by text, and recognises synthetic speech of names and plurals ("Siobhan Nguyen", "Mohammed Al-Rashid", "openings and details") to check they are audible. Recognition is not a listener: some names are close, not right (a name from another language gets an English reading). espeak-ng is GPL-3.0; it is loaded at run time and not copied here.

## Interruptions (A-43, R-180, R-194 to R-201)
The microphone is open for the whole call and the worker listens while it speaks (protocol version 2: three threads, a `cancel` message, a `speech_confirmed` event after 300 ms of voiced audio, `VOICE_BARGE_IN_MS`). What an interruption means is decided in `voice/interruptions.py` from plain data and applied in `voice/session.py`:

1. **Duck first, decide on the words.** Speech for 300 ms lowers the volume in the page; the transcript then decides. A backchannel from a fixed list ("mm-hmm", "okay", "yeah", "right", ...), an empty transcript, or a transcript that is mostly the assistant's own words (its echo) is a *false interruption*: the volume returns and nothing is sent to the agent. Anything else is real: the page stops, the worker cancels, and audio for cancelled requests is ignored by request id.
2. **The history keeps what was heard.** The page reports how much of each sentence played; the agent's last reply is cut to the sentences played in full (`Agent.trim_last_reply`).
3. **By what was playing.** A read-back whose details were not all heard is dropped, a later yes does not count, and it is said again and needs a fresh yes. A confirmation code not fully spoken is never counted as delivered: it is offered again, said on a yes, and an event is recorded if the call ends without it. An emergency or crisis message is never cut and is said once more if talked over. An interrupted goodbye cancels the hang-up. Speech while the agent is thinking cancels the turn and merges both utterances (`Agent.checkpoint` / `rollback`), unless a commit is running, which completes whole, after which the result is told and a change offered.

What is proved where: CI drives every rule through the real session and a fake worker that speaks the real protocol (`tests/voice/test_session_interruptions.py`), the threaded worker over live pipes (`test_worker_threads.py`), the page's playback controller under Node (`test_playback_js.py`), and the agent-core hooks (`tests/agent/test_agent_interruptions.py`). `make voice-models-test` (manual) mixes a synthetic patient (our TTS in another voice) over the assistant's playback with the real worker: a real sentence stops the reply and is heard, "yeah, okay" and the assistant's own voice dip the volume and it returns, steady noise never lowers it, and a cancel shortens the synthesis. Synthetic speech is cleaner than a person's, and the recogniser can mishear a synthetic voice (at 0.8 speed it wrote "Okay." as "Hello K."), so these tests show the chain works, not how real callers behave.

### State of the art, Dec 2026
Read on 9 and 10 December 2026 from the pages named (the figures quoted, such as LiveKit's 0.5 s default and NVIDIA's 78 phrases, are as those pages stated them on that day). "Adopted" means in this repository; "measured effect" is what a test or run here showed, not a claim about the other product.

| Practice | Source | Adopted? | Measured effect here |
|---|---|---|---|
| Lower the volume on the first speech and resume if it turns out to be a false interruption, instead of stopping at once | [LiveKit turn-taking tuning](https://docs.livekit.io/agents/logic/turns/tuning/): `false_interruption_timeout` 2.0 s, `resume_false_interruption` true | Yes, as duck then unduck on the transcript (no timeout: the words decide) | A synthetic "yeah, okay" and the assistant's own echo both restored the volume (manual real-model tests, not committed output: 4 of 5 passed at first; the fifth failed because the recogniser wrote a slowed "Okay." as "Hello K.", so the test now uses a normal-speed "Yeah, okay", which tunes the test, not the product, and a worker pipe leak was fixed) |
| A minimum speech length before an interruption counts | LiveKit `interruption.min_duration` default 0.5 s | Yes, 300 ms, `VOICE_BARGE_IN_MS`, not tuned on human speech | A 64 ms click never lowers the volume (unit and session tests) |
| Tell a backchannel from an interruption by exact phrase match, only while the bot is speaking | [NVIDIA NeMo voice agent](https://docs.nvidia.com/nemo/labs-voice-agent/about/core-concepts/speech-pipeline/turn-taking-backchannels) (78 phrases, exact match after normalising) | Yes, with a list of about 25; "yes" and "no" are left out on purpose because they answer a question | All list phrases and the near-misses ("yeah but", "okay but what about Tuesday") are covered in `test_interruptions.py` |
| An audio model that tells backchannels from barge-ins ("adaptive interruption handling") | [LiveKit adaptive interruption handling](https://docs.livekit.io/agents/logic/turns/adaptive-interruption-handling.md): Python SDK 1.5.0 or later, on by default only on LiveKit Cloud | Considered, not adopted: it is a cloud service and needs the LiveKit SDK; the transcript-based rule needs neither | Not measured |
| Require a minimum word count before the bot is interrupted | Pipecat `MinWordsUserTurnStartStrategy`; LiveKit `min_words` ("Requires STT") | Considered, not adopted: our recogniser is offline, so words exist only after the turn ends | Not measured |
| Cut the assistant's history to what was actually played | OpenAI Realtime `conversation.item.truncate` with `audio_end_ms` (read through a summary of the page, not its verbatim text, so details are unconfirmed); [Pipecat interruptions](https://docs.pipecat.ai/pipecat/fundamentals/interruptions.md): "only text actually spoken" is committed | Yes (`trim_last_reply`, sentence granularity, from page-reported progress) | The next model request holds only the heard sentences (`test_agent_interruptions.py`) |
| On an interruption, drain queued audio, stop the synthesis and discard queued frames | Pipecat interruptions page | Yes: browser stop, a worker `cancel`, stale audio dropped by request id | The real engine stopped early on a cancel (manual test); two replies never overlap (session tests) |
| Cancel the in-flight language-model call on an interruption | Pipecat cancels the completion mid-stream | Considered, not adopted: the agent core runs a blocking call in a thread that cannot be cancelled; the turn is waited for, rolled back and merged instead | Merge tests show one reply for two utterances; the cost is the wait for the cancelled call |
| Echo cancellation in the browser, not a server-side canceller | WebRTC `echoCancellation` (already requested, A-34) | Yes, plus a transcript check as a second line (a transcript that is the assistant's own words is an echo) | A real-audio test feeds the assistant's voice back and the reply goes on |

Not yet in this table and still to be built: streaming speech recognition (it needs a streaming model that runs through sherpa-onnx on this Mac), and the Claude API features the brief lists (turn-scoped system messages, tool changes mid-conversation, structured outputs for the confirmation classifier, streaming, OpenTelemetry), which each get their rows in the pull request that adopts them.

## How a call ends, and silence (A-39, A-44, R-176 to R-179)
All of this is decided in `voice/lifecycle.py` from the patient's words and a clock, with fixed lines and no model call, so the prompt stays frozen (R-150).

- **A goodbye.** A whole utterance that is only a closing phrase (bye, goodbye, that's all, I'm done, hang up, drop the call, with small words such as "okay" or "thanks" allowed around it) gets one fixed goodbye, and the call ends after it has played. A longer sentence that holds the words ("I'm done with Monday, what about Tuesday") is a request, and a bare "no thanks" is not a goodbye because it may answer an open question. With a read-back pending the agent receives what was said and its confirmation gate alone decides whether it is a yes, so "yes, thanks, bye" never hangs up on a patient who thinks they have booked. An interrupted goodbye cancels the hang-up (A-43). The agent saying goodbye never ends a call.
- **Abuse.** Only language aimed at the assistant counts (insults and commands such as "shut up", or "you" with an insult). The first time gets a calm fixed warning, the second a fixed closing line and the end of the call. A rude word on its own, a patient calling themselves an idiot, a complaint about a thing ("a stupid thing to do", "my stupid computer"), a person's name, and words that contain a rude word are not abuse. The exact lists are in A-44 and a test fails if A-44 and the code drift apart.
- **An emergency in the same utterance** is answered first by the agent and nothing else in that utterance is acted on, so a patient in distress is never hung up on, asked to be brief or counted as abusive. That includes an utterance cut at 30 s.
- **While the agent thinks,** what the patient says is merged into the turn (A-43), except abuse or a goodbye: the turn is answered as it stands and the goodbye or the warning is decided afterwards.
- **A read-back waiting.** A voice-only line must not let a later "yes" carry over to a read-back that is still waiting (R-28, R-31): the reprompt asks the read-back again, and the abuse warning and the request to be brief drop it.
- **Silence.** The clock runs only while the assistant is listening, starts when a reply has finished playing, stops when the patient begins to speak and starts again after a cough or an utterance with nothing in it. After 8 s the assistant asks if the patient is still there; after 20 s more it says goodbye and ends the call. A real turn clears the reprompt.
- **Too long.** An utterance cut at 30 s is not acted on; the patient is asked to say it again more briefly.

What is proved: `tests/voice/test_lifecycle.py` (the phrase rules, with the traps) and `tests/voice/test_session_lifecycle.py` (every rule through the session and a fake worker, with the silence clock on fake time). Each test was checked by hand against removing the rule it covers; that check is not committed as a mutation run, so CI does not repeat it.

Read on 10 December 2026 for this section (the pages named; the figures are as they stated them):

| Practice | Source | Adopted? | Measured effect here |
|---|---|---|---|
| A timer sets the caller "away" after silence; reprompting and ending are the application's own code | LiveKit [sessions](https://docs.livekit.io/agents/logic/sessions.md): `user_away_timeout`, default 15.0 s; the example asks "still present?" up to 3 times, 10 s apart, then shuts down (example values, not defaults) | Yes, as a timer in code: 8 s to one reprompt, 20 s more to the goodbye (your numbers, A-39) | Fake-time tests for each step; real silence timing not yet measured on a call |
| The idle timer starts when the bot stops speaking, and the retry count is the application's | Pipecat [detecting user idle](https://docs.pipecat.ai/pipecat/fundamentals/detecting-user-idle.md): `user_idle_timeout` (example 5.0; "5-10 seconds work well"; no default stated) | Yes: the clock starts when a reply has finished playing, never while the assistant thinks or speaks | `test_the_silence_clock_never_runs_while_the_assistant_thinks_or_speaks` |
| The model ends the call when the caller says goodbye (an `end_conversation` tool: "Call this when the user says goodbye or the task is complete") | Pipecat [pipeline termination](https://docs.pipecat.ai/pipecat/learn/pipeline-termination.md) example. The LiveKit pages read describe no goodbye detection, only `session.shutdown()` from code | Considered, not adopted: it needs a prompt or tool change and a cassette re-recording (R-150), and a model that hangs up on "I'm done with Monday" is worse than a strict phrase rule | Not measured |
| A pipeline-level idle timeout that cancels the call | Pipecat termination page: `idle_timeout_secs`, "Default is 300 seconds", cancel on by default | Not adopted: our own clock ends a silent call after 28 s | Not measured |

## When something fails (A-51, R-184, R-187, R-230 to R-234)
What the patient sees and what the server does, one line each; the exact rules are in A-51.
- **Microphone refused, missing, in use, or no microphone API.** The page opens the microphone before the WebSocket, so nothing is half-open; it says why (blocked: how to allow it for the page; none found; another program may be using it; anything else) and that the page works by voice only, and Start call works again. There is no typed fallback on the page. A permission prompt that is never answered is not handled.
- **Connection lost.** On a close or error the page stops the sound, the microphone and the audio context and says one of: the assistant could not be reached (closed before `ready`), the connection was lost (closed after `ready`), or the call ended (after Hang up or an error the server marked as the end). Start call works again. The server ends the call and closes the agent when the browser goes.
- **Synthesis fails.** The reply text is on the page (an agent reply is sent before its audio; a line the voice layer made is sent as text when its first sentence fails) with one notice that it could not be spoken, and the call goes back to listening, or ends if it was a goodbye. A sentence with a confirmation code that fails is written on the page, never counted as heard, and recorded as `code_not_delivered` when the call ends.
- **Other worker errors.** A fixed line chosen by the error code, never the engine's text. A recognition failure asks the patient to say it again and the silence clock starts again; an unrecognised code gets a general line and the call goes on (a worker that cannot go on exits and the call ends as before).
- **Agent or API.** An agent that cannot be built, or fails during a turn, is told to the caller with a fixed line, the call ends and the agent is closed.

## Turn taking (A-35, R-165)
- **Automatic (default).** Silero marks speech; the turn ends after 700 ms of silence (`VOICE_SILENCE_MS`); speech with under 300 ms voiced is dropped (`VOICE_MIN_UTTERANCE_MS`); a turn is cut at 30 s; 320 ms before the first speech frame is kept. These are starting values, not tuned.
- **Push to talk.** The page switch (or `mode` message) makes the turn the audio between button or Space down and up; the VAD is ignored. It exists as the fallback if automatic detection misbehaves in a demonstration.
- Smart Turn is not used (A-32).

## Latency
**Measured components** (`make voice-bench`, 5 runs, 9 December 2026, Intel i7-9750H, Python 3.15, models loaded, other apps open so the load average was about 4):

| Step | Median | Worst | Note |
|---|---|---|---|
| TTS, short sentence, first audio | 0.52 s | 0.54 s | 1.4 s of speech, 0.36x real time |
| TTS, two sentences, first audio | 1.30 s | 1.32 s | 7.6 s of speech, 0.38x real time |
| STT, 5 s clip | 0.35 s | 0.37 s | the clip is synthetic speech, not a human voice |
| Peak memory, both engines in one process | 1.94 GB | | VAD not included |

**End to end.** The page shows, for every turn, the wait for silence (the configured threshold), recognition time, agent time, time to the first synthesized audio, and their sum as "first answer audio". That sum is computed by the server (`tests/voice/test_session.py`); it leaves out browser capture, the pipe and playback buffering, and it has not yet been measured against a live model. The Part 1 smoke run gave 1.8 to 2.4 s per warm model call and a tool turn makes two, so a tool turn is expected to be well above 3 s; that expectation is an estimate, not a result.

**Two metrics** (to be reported with measurements at [E]): "first audio", where a holding phrase counts, target 1.5 s; and "first answer audio", measured and reported as it is. The holding phrase, streaming the model's reply and a model comparison are not built yet.

## Limitations of this version
- Interruptions work as above, but the 300 ms threshold, the phrase list and the echo check were tuned only on synthetic speech. The page's wiring of duck, stop and progress to `playback.js` is checked by reading `app.js`, not by running it in a browser. Playback progress reaches the server every 200 ms, so "heard" can be up to 200 ms stale at the moment of an interruption.
- No holding phrase and no reply length cap. The 30 s limit reaches the session as an argument from `main.py`; the pass-through itself has no test (the argument is required, so leaving it out is a type error), and a detector test shows a cut utterance reports a length at or over the limit. The silence times (8 s, then 20 s), the closing phrases and the abuse list are fixed in code (A-44) and were checked on typed text, not on real speech: a recogniser that writes "bye" as "buy" would not end the call, and an insult it mishears is not counted.
- Pronunciation was checked by recognising synthetic speech, not by a person listening; a name from another language gets an English reading.
- A worker crash ends the call with a message; it is not restarted (R-162 is recorded, not built). A hang-up mid-reply leaves the worker finishing the queued sentences; the next call ignores them (request ids are unique across calls) but waits behind them.
- One call at a time; a second caller is told the line is busy. Transcripts are not saved.
- The browser page is not driven in a real browser by an automated test. `tests/voice/test_web.py` checks the microphone settings in the source, and, when Node is installed, syntax-checks the scripts and runs the capture worklet on a tone to show it emits 16 kHz frames of 512 samples. `tests/voice/test_failures_js.py` runs the real `app.js` under Node against stubbed browser objects (document, WebSocket, AudioContext, getUserMedia) to check the failure behaviour above; that proves the page's own logic, not what Chrome does with a refused permission or a dropped network. The microphone, the WebSocket and playback in a browser need a manual run, and the failure messages have not been seen in one.
- Real models are tested by hand (`make voice-models-test`): synthesis to recognition round trip, and a whole call over the WebSocket against the real worker with a stub agent. CI uses the fake worker.

## Commands
```bash
make voice-models        # once, about 830 MB
make voice               # http://localhost:8765
make voice-bench         # the table above
make voice-models-test   # real models, manual
```
