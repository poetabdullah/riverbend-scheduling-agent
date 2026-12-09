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

Not yet in this table and still to be built: silence handling, streaming speech recognition (it needs a streaming model that runs through sherpa-onnx on this Mac), and the Claude API features the brief lists (turn-scoped system messages, tool changes mid-conversation, structured outputs for the confirmation classifier, streaming, OpenTelemetry), which each get their rows in the pull request that adopts them.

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
- No silence reprompt, no holding phrase, no reply length cap, no closing-phrase detection: the hang-up after a goodbye exists (`say_goodbye_and_hang_up`) but nothing calls it yet.
- Pronunciation was checked by recognising synthetic speech, not by a person listening; a name from another language gets an English reading.
- A worker crash ends the call with a message; it is not restarted (R-162 is recorded, not built). A hang-up mid-reply leaves the worker finishing the queued sentences; the next call ignores them (request ids are unique across calls) but waits behind them.
- One call at a time; a second caller is told the line is busy. Transcripts are not saved.
- The browser page is not driven in a real browser by an automated test. `tests/voice/test_web.py` checks the microphone settings in the source, and, when Node is installed, syntax-checks both scripts and runs the capture worklet on a tone to show it emits 16 kHz frames of 512 samples; the microphone, the WebSocket and playback in a browser need a manual run.
- Real models are tested by hand (`make voice-models-test`): synthesis to recognition round trip, and a whole call over the WebSocket against the real worker with a stub agent. CI uses the fake worker.

## Commands
```bash
make voice-models        # once, about 830 MB
make voice               # http://localhost:8765
make voice-bench         # the table above
make voice-models-test   # real models, manual
```
