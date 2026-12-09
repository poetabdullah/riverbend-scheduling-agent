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
- The server listens on 127.0.0.1 and refuses a WebSocket whose `Origin` is not its own host (R-167).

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
- One turn at a time. While the agent thinks or speaks, microphone audio is dropped; there is no barge-in and no cancelling of speech.
- No silence reprompt, no holding phrase, no reply length cap.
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
