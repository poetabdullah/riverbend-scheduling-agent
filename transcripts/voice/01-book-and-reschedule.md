# A patient books a follow-up visit by voice, then moves it

- Source: a live run on 10 December 2026 15:41 UTC of the whole voice pipeline: the voice server, the real speech worker (Silero VAD, Parakeet, Kokoro) and the agent against `claude-sonnet-5-5`.
- The patient is a synthetic voice (Kokoro speaks the patient's lines); the patient's words below are what the speech recogniser heard. All patients are fictional.
- Times are seconds from the start of the call. Lines marked fixed are said by the voice layer without a model call.

**[   7.6 s] Patient:** Hi, I'd like to book a follow-up visit next week in the afternoon.

**[  12.9 s] Assistant:** I have Follow-up Visit openings on Monday 14 December at 1:00 PM MST, Tuesday 15 December at 2:45 PM MST, Wednesday 16 December at 4:30 PM MST, Thursday 17 December at 1:00 PM MST, and Friday 18 December at 2:45 PM MST. Which one suits you, and is the appointment for you, the person typing?

**[  25.3 s] Patient:** The first one works, it's for me, my name is Jordan Smith and I was born on March 4th, 1985.

**[  28.2 s] Assistant:** I'll book a Follow-up Visit on Monday 14 December at 1:00 PM MST for Jordan Smith, born 4 March 1985. Shall I go ahead?

**[  32.6 s] Patient:** Yes, please go ahead.

**[  35.3 s] Assistant:** Your Follow-up Visit is booked for Monday 14 December at 1:00 PM MST, and your confirmation code is TWZ7-Z57Q. Would you like me to repeat the code or help with anything else?

**[  42.3 s] Patient:** Actually, could I move that to a different day? Maybe Wednesday.

**[  46.2 s] Assistant:** On Wednesday 16 December I have openings at 8:30 AM MST, 10:30 AM MST, 12:30 PM MST, 2:30 PM MST, and 4:30 PM MST. Which time would you like for your Follow-up Visit?

**[  52.8 s] Patient:** The first one is fine.

**[  55.6 s] Assistant:** I'll move your Follow-up Visit from Monday 14 December at 1:00 PM MST to Wednesday 16 December at 8:30 AM MST, and we ask for at least 24 hours' notice for changes. Shall I go ahead?

**[  61.2 s] Patient:** Yes, that's right.

**[  63.9 s] Assistant:** Your Follow-up Visit is now moved to Wednesday 16 December at 8:30 AM MST. Your confirmation code is still TWZ7-Z57Q. Is there anything else I can help with?

**[  69.6 s] Patient:** No that's all thank you. Goodbye.

**[  71.1 s] Assistant:** You're welcome, Jordan. Your Follow-up Visit is set for Wednesday 16 December at 8:30 AM MST. Goodbye!

## Latency per turn

| Turn | Wait for silence | Recognition | Agent | Speech first audio | First answer audio |
|---|---|---|---|---|---|
| 1 | 700 ms | 259 ms | 5377 ms | 1374 ms | 7710 ms |
| 2 | 700 ms | 420 ms | 2854 ms | 3361 ms | 7335 ms |
| 3 | 700 ms | 130 ms | 2696 ms | 3925 ms | 7451 ms |
| 4 | 700 ms | 278 ms | 3871 ms | 5115 ms | 9964 ms |
| 5 | 700 ms | 126 ms | 2783 ms | 4626 ms | 8235 ms |
| 6 | 700 ms | 119 ms | 2674 ms | 2247 ms | 5740 ms |
| 7 | 700 ms | 184 ms | 1581 ms | 542 ms | 3007 ms |
| median / worst | | | | | 7451 ms / 9964 ms |

## Model use for this call

13 model calls; input 18646 tokens, output 1152, cache write 0, cache read 56056; about $0.054 at the published prices.
