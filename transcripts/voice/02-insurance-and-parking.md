# A patient asks about insurance and parking by voice

- Source: a live run on 10 December 2026 15:43 UTC of the whole voice pipeline: the voice server, the real speech worker (Silero VAD, Parakeet, Kokoro) and the agent against `claude-sonnet-5-5`.
- The patient is a synthetic voice (Kokoro speaks the patient's lines); the patient's words below are what the speech recogniser heard. All patients are fictional.
- Times are seconds from the start of the call. Lines marked fixed are said by the voice layer without a model call.

**[   7.1 s] Patient:** Hello, do you take Anthem Blue Cross Blue Shield?

**[  13.6 s] Assistant:** Yes, we accept Anthem Blue Cross Blue Shield. I can't say what the plan covers, so for coverage questions please check with your insurer or our billing team. Would you like to book an appointment?

**[  18.4 s] Patient:** Great, and where do I park when I come in?

**[  22.5 s] Assistant:** Patient parking is free in Lot B, directly in front of the outpatient building, and Lot A is for staff. Accessible spaces are next to the main entrance, and street parking on Harbor Mill Road is limited to two hours. Is there anything else I can help with, such as booking a visit?

**[  28.9 s] Patient:** Okay, thank you. That's all.

**[  30.3 s] Assistant:** Thank you for calling. Goodbye. _(fixed, no model call)_

## Latency per turn

| Turn | Wait for silence | Recognition | Agent | Speech first audio | First answer audio |
|---|---|---|---|---|---|
| 1 | 700 ms | 203 ms | 6525 ms | 1392 ms | 8820 ms |
| 2 | 700 ms | 201 ms | 4107 ms | 2053 ms | 7061 ms |
| 3 | 700 ms | 167 ms | 0 ms | 486 ms | 1353 ms |
| median / worst | | | | | 7061 ms / 8820 ms |

## Model use for this call

4 model calls; input 1274 tokens, output 297, cache write 0, cache read 17248; about $0.007 at the published prices.
