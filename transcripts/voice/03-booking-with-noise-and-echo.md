# A patient books by voice in a noisy room, with the assistant's voice in the microphone

- Source: a live run on 10 December 2026 18:30 UTC of the whole voice pipeline: the voice server, the real speech worker (Silero VAD, Parakeet, Kokoro) and the agent against `claude-sonnet-5-5`.
- The patient is a synthetic voice (Kokoro speaks the patient's lines); the patient's words below are what the speech recogniser heard. All patients are fictional.
- Times are seconds from the start of the call. Lines marked fixed are said by the voice layer without a model call.

**[  12.7 s] Patient:** Hello, this is the Riverbend General Hospital Scheduling Assistant. Hi, I'd like to book a follow-up visit next week in the afternoon.

**[  17.5 s] Assistant:** I have Follow-up Visit openings on Monday 14 December at 1:00 PM MST, Tuesday 15 December at 2:45 PM MST, Wednesday 16 December at 4:30 PM MST, Thursday 17 December at 1:00 PM MST, and Friday 18 December at 2:45 PM MST. Which one would you like?

## Noise and echo

White noise about 10 dB below the patient's speech was added to every patient line, and the assistant's own voice was fed back into the microphone at about a quarter of its level, as a speaker next to a microphone would.

- The patient said 4 lines; the voice layer treated 1 as turns (FALSE OR MISSING TURNS).
- Set aside by the voice layer, by reason: 1 x unclear.

## Latency per turn

| Turn | Wait for silence | Recognition | Agent | Speech first audio | First answer audio |
|---|---|---|---|---|---|
| 1 | 0 ms | 0 ms | 4855 ms | 1522 ms | 6377 ms |
| median / worst | | | | | 6377 ms / 6377 ms |

## Model use for this call

2 model calls; input 792 tokens, output 235, cache write 4312, cache read 4312; about $0.015 at the published prices.
