# Part 2, session 10: QA review of speech tests and docs

- Log: a subagent of the main session (qa-reviewer), converted from its own log
- First entry 2026-12-09 15:56 UTC; last entry 2026-12-09 15:58 UTC


## User — 2026-12-09 15:56 UTC

> QA-review the speech-rendering change in ~/Desktop/Coding/riverbend-scheduling-agent (branch feature/022-speech-rendering). Rows: R-185, R-186, R-192 in docs/REQUIREMENTS.md; A-41 in docs/ASSUMPTIONS.md; rows SP-01..SP-12 and the Safety/Call tables touching speech in docs/EDGE_CASES.md; tests: tests/voice/test_rendering.py, test_lexicon_guard.py, test_speech_split.py, test_session.py (last test), tests/voice/test_engines_models.py (manual, real models), tests/voice/corpus.py. Check: (1) does each SP row's Expected match what its named test really asserts (list overclaims)? (2) boundary cases missing from tests: 12:00 AM, 12:xx PM, midnight/noon wording, minutes 01-09, 24h clock, 10-19 hours, 31st, years 1900/2000-2009, numbers 999999/1000000, phone formats, code at start/end of sentence, code in lower case, two codes in one reply, digits adjacent to letters; (3) is any claim in docs/VOICE.md or A-41 not shown by code or a test (e.g. 'no word skipped' relies on a manual model test; is that stated honestly?); (4) flaky or slow tests; (5) are R-185 and R-186 each one testable sentence matching A-41. Read-only; at most 7 blocker/major findings with concrete suggested edits.


## Assistant — 2026-12-09 15:56 UTC

- `Grep` `R-185|R-186|R-192`
↳ 160:| R-185 | Before synthesis, times, dates, years, phone numbers and the time-zone abbreviation are rendered as words, and the rendered text contains no digit or symbol the speech engine cannot say…
  161:| R-186 | Every word the speech engine receives from a seed string or fixed phrase is in the speech lexicon or has been rendered to words that are. | Decision; A-41 | decided | voice/worker/lexic…
  167:| R-192 | Before synthesis, confirmation codes and handoff references are rendered letter by letter with the phonetic alphabet ("four, M as in Mike"). | Decision; A-41 | decided | voice/rendering…
- `Grep` `A-41`
↳ 69:[Omitted long matching line]
- `Grep` `SP-\d\d`
↳ 122:| SP-01 | A time such as "12:00 PM", "8:00 AM", "3:45 PM" | "twelve noon", "eight o'clock in the morning", "three forty five in the afternoon" | voice | exists | tests/voice/test_rendering.py | R…
  123:| SP-02 | A date with a weekday | "Monday the fourteenth of December" | voice | exists | tests/voice/test_rendering.py | R-185 |
  124:| SP-03 | A year | Said in the usual two-part way ("twenty twenty six") | voice | exists | tests/voice/test_rendering.py | R-185 |
  … (9 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/rendering.py`
↳ 1 """Render a reply for the ear: numbers, times, dates, phone numbers and codes become words (A-41).
  2
  3 The speech engine has no English number handling and silently drops what it cannot say, so
  … (195 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_rendering.py`
↳ 1 """Rendering a reply for the ear (A-41, R-185, R-192): digits become words, codes are spelled."""
  2
  3 from __future__ import annotations
  … (181 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_lexicon_guard.py`
↳ 1 """The unknown-word guard (A-41, R-186): no word the lexicon lacks is left for the engine."""
  2
  3 from __future__ import annotations
  … (155 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_speech_split.py`
↳ 1 """Splitting a reply into pieces to synthesize (R-185)."""
  2
  3 from __future__ import annotations
  … (20 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/corpus.py`
↳ 1 """Text a patient may hear: the seed, fixed phrases, recorded replies, made-up sentences."""
  2
  3 from __future__ import annotations
  … (55 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/lexicon.py`
↳ 1 """Never let the speech engine drop a word (A-41, R-186).
  2
  3 The engine looks every word up in a pronunciation lexicon and silently skips the ones it does not
  … (111 more lines)
- `Grep` `A-41`
↳ 69:A-41
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/ASSUMPTIONS.md`
↳ 69 | A-41 | Speech is rendered for the ear in the voice layer, never in the agent's text | Before synthesis the voice layer (`voice/rendering.py`) turns the reply into words: times ("12:00 PM" is "tw…
- `Grep` `render|speech|lexicon|skipped|A-41`
↳ 7: browser page voice server (Python 3.15) speech worker (subprocess)
  10: 16 kHz mono PCM, 32 ms <------- transcript, reply, 24 kHz speech <-------> TTS (Kokoro v1.0 fp32)
  21:| Speech to text | NVIDIA Parakeet TDT 0.6B v2, int8, through sherpa-onnx | Offline (whole utterance), English |
  … (10 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_engines_models.py`
↳ 1 """The real speech engines and the real worker process, on the downloaded models (R-168).
  2
  3 Manual: `make voice-models-test` (needs `make voice-models` first). These prove the integration on
  … (222 more lines)
- `Grep` `render_for_speech|guard_unknown_words|load_lexicon`
↳ src/riverbend/voice/rendering.py:181:def render_for_speech(text: str) -> str:
  src/riverbend/voice/session.py:19:from riverbend.voice.rendering import render_for_speech
  src/riverbend/voice/session.py:159: spoken = render_for_speech(
  … (5 more lines)
- `Grep` `render|speech`
↳ 17:from tests.voice.fakes import silence_frame, speech_frame
  58: await self.session.on_microphone(speech_frame())
  101:def test_a_spoken_turn_goes_through_the_agent_and_comes_back_as_speech() -> None:
  … (5 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_session.py`
↳ 350 release.set()
  351 await eventually(lambda: call.agent.closed)
  352
  … (22 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/speech.py`
↳ 1 """Splitting a reply into pieces to speak. Rendering for the ear (codes, dates) comes later."""
  2
  3 from __future__ import annotations
  … (21 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/session.py`
↳ 145 reply = await asyncio.shield(self._handling)
  146 except Exception as problem: # noqa: BLE001 - reported to the caller, logged by type only
  147 logger.error("the agent failed on a spoken turn: %s", type(problem).__name__)
  … (37 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/engines.py`
↳ 140 folder = paths.kokoro
  141 kokoro = sherpa_onnx.OfflineTtsKokoroModelConfig(
  142 model=str(folder / "model.onnx"),
  … (33 more lines)
- `Grep` `voice|fail_under|omit`
↳ 29:riverbend-voice = "riverbend.voice.main:main"
  93:# (voice/worker/engines.py), behind interfaces that are typed.
  118: "voice: speech worker protocol, turn detection and the call session; fake speech engines",
  … (2 more lines)
- `Grep` `Synthesize\(|_say\(|render_for_speech`
↳ src/riverbend/voice/protocol.py:59:class Synthesize(_Message):
  src/riverbend/voice/rendering.py:181:def render_for_speech(text: str) -> str:
  src/riverbend/voice/session.py:19:from riverbend.voice.rendering import render_for_speech
  … (6 more lines)
- `Grep` `speech|spoken|spell|lexicon|rendered|OOV|noon`
↳ 71:| IN-02 | A plan name misheard by the recogniser | A near match or a question, never a guess | voice, agent | new | TBD [spoken input] | R-181 |
  75:| VF-03 | A name or date of birth misheard twice | The agent offers to have it spelled, then a handoff | voice | new | TBD [spoken input] | R-182 |
  76:| VF-04 | A code said as "M as in Mike" or in digit groups | Written as the code | voice | new | TBD [spoken input] | R-181 |
  … (19 more lines)
- `Grep` `"replies"`
↳ tests/evals/cassettes/blood_test_means_lab_work.json:1
  tests/evals/cassettes/book_followup.json:1
  tests/evals/cassettes/book_for_someone_else.json:1
  … (4 more lines)
- `Grep` `\(\d{3}\)|\d{3}[-. ]\d{4}|\+\d`
↳ 6: "phone": "(303) 555-0142",
- `Grep` `MAX_TEXT_CHARS\s*[:=]|CODE_LENGTH\s*[:=]|CODE_ALPHABET\s*[:=]|HANDOFF_REFERENCE_LENGTH\s*[:=]`
↳ src/riverbend/domain/verification.py:22:CODE_ALPHABET = (
  src/riverbend/domain/verification.py:25:CODE_LENGTH = 8
  src/riverbend/domain/verification.py:33:HANDOFF_REFERENCE_LENGTH = 6
  … (2 more lines)
- `Grep` `\d{1,2}:\d{2}`
↳ 19: "monday": { "open": "08:00", "close": "17:00" },
  20: "tuesday": { "open": "08:00", "close": "17:00" },
  21: "wednesday": { "open": "08:00", "close": "17:00" },
  … (3 more lines)
- `SubagentHandback` `major | ~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_rendering.py:93-130 (src rendering.py:53) | `_TIME_24H` is never run through `ren…`
↳ {"success":true,"message":"Report delivered to your caller."}
