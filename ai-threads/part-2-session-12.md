# Part 2, session 12: QA review of pronunciation tests and docs

- Log: a subagent of the main session (qa-reviewer), converted from its own log
- First entry 2026-12-09 17:00 UTC; last entry 2026-12-09 17:02 UTC


## User — 2026-12-09 17:00 UTC

> QA-review the pronunciation change in ~/Desktop/Coding/riverbend-scheduling-agent (branch feature/023-natural-pronunciation, uncommitted working tree). Rows: SP-07..SP-11, SP-18..SP-29 in docs/EDGE_CASES.md; R-185, R-186, R-193 in docs/REQUIREMENTS.md; A-41 and A-42 in docs/ASSUMPTIONS.md; docs/VOICE.md 'What is said aloud'. Tests: tests/voice/test_espeak.py, test_phonemes.py, test_corpus_sayable.py, test_rendering.py, test_worker_main.py, test_supervisor.py, test_engines_models.py (manual, real models), corpus.py. Check: (1) does each row's Expected match what its named test asserts (list overclaims; 'exists' rows must be proven by CI, manual ones marked manual)? (2) boundary cases missing: empty text, punctuation-only text, a single word longer than the chunk limit, text with only digits, mixed-case homographs, a name with a hyphen or apostrophe, a name not in the lexicon appearing twice (cache), apostrophe variants, non-Latin script input (e.g. a Chinese or Arabic name typed in the transcript), emoji, very long replies; (3) are the tests deterministic across platforms (espeak-ng version differences between the Mac wheel and the Linux wheel used in CI: do any assertions depend on exact IPA strings that may differ between versions?); (4) claims in docs not shown by code or test; (5) is the A-42 'measured' paragraph backed by a command someone can re-run (is the spike script in the repo?); (6) the GPL-3.0 note: is it accurate and visible enough? Read-only. At most 7 blocker/major findings with concrete suggested edits.


## Assistant — 2026-12-09 17:00 UTC

- `Grep` `SP-(0[7-9]|1[01]|1[89]|2[0-9])\b`
↳ 128:| SP-07 | Every word of the seed, the recorded replies and fixed sample sentences with names, codes and phone numbers | Every word gets phonemes, none is a symbol the engine lacks, and the engine…
  129:| SP-08 | A name the lexicon lacks ("Siobhan", "Nguyen", "Xiomara", "Mohammed Al-Rashid", "O'Neil") | Said naturally from espeak-ng's phonemes, never skipped and never spelled | voice | exists | …
  130:| SP-09 | A contraction the lexicon lacks ("that's", "what's") | Said naturally, as one word | voice | exists | tests/voice/test_espeak.py | R-186 |
  … (14 more lines)
- `Grep` `R-(185|186|193)\b`
↳ 160:| R-185 | Before synthesis, times, dates, years, phone numbers, the time-zone abbreviation, numbers and symbols in a reply are written as words, so no digit or symbol is left for the speech engin…
  161:| R-186 | A word of a reply that the speech lexicon lacks is spoken from espeak-ng's phonemes and never skipped; it is spelled letter by letter only when espeak-ng returns nothing for it. | Decis…
  168:| R-193 | If the pronunciation library (espeak-ng) cannot be loaded the speech worker refuses to start, and the caller is told so in plain words. | Decision; A-42 | decided | voice/worker/__main_…
- `Grep` `^(##|###)? ?.*A-4[12]`
↳ 69:[Omitted long matching line]
  70:[Omitted long matching line]
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/phonemes.py`
↳ 1 """Text to the speech engine's phonemes, so no word is skipped or spelled out (A-42, R-186).
  2
  3 The engine would look each word up in its lexicon and silently skip the ones it lacks: names,
  … (144 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_phonemes.py`
↳ 1 """Words to the engine's phonemes (A-42, R-186): the lexicon first, espeak-ng for the rest."""
  2
  3 from __future__ import annotations
  … (161 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_espeak.py`
↳ 1 """The espeak-ng wrapper against the real library, which ships in the wheel (A-42, R-186, R-193)."""
  2
  3 from __future__ import annotations
  … (56 more lines)
- `Grep` `A-4[12]`
↳ 69:A-41
  69:A-42
  69:A-42
  … (4 more lines)
- `Glob` `src/riverbend/voice/worker/*.py`
↳ src/riverbend/voice/worker/__init__.py
  src/riverbend/voice/worker/loop.py
  src/riverbend/voice/worker/espeak.py
  … (3 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_corpus_sayable.py`
↳ 1 """Whatever the agent may say reaches the speech engine as phonemes, none skipped (A-42, R-186).
  2
  3 The seed, every recorded reply and the made-up sentences are rendered, then phonemized with the
  … (41 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_engines_models.py`
↳ 1 """The real speech engines and the real worker process, on the downloaded models (R-168).
  2
  3 Manual: `make voice-models-test` (needs `make voice-models` first). These prove the integration on
  … (288 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/ASSUMPTIONS.md`
↳ 68 | A-40 | What the voice layer does with what it may have misheard | Spoken forms are turned into written ones in the voice layer before the text reaches the agent (number words to digits, "half pa…
  69 | A-41 | Speech is rendered for the ear in the voice layer, never in the agent's text | Before synthesis the voice layer (`voice/rendering.py`) turns the reply into words: times ("12:00 PM" is "tw…
  70 | A-42 | How names, plurals and any word the pronunciation lexicon lacks are pronounced | The worker phonemizes the whole utterance itself and gives the speech engine phonemes instead of text. Eac…
- `Grep` `GPL|espeak|spike`
↳ docs/ASSUMPTIONS.md:2
  docs/EDGE_CASES.md:9
  docs/REQUIREMENTS.md:2
  … (17 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/espeak.py`
↳ 1 """A thin ctypes wrapper over espeak-ng's text-to-phonemes call (A-42).
  2
  3 The speech engine's pronunciation lexicon lacks names and many plurals; espeak-ng can say any
  … (69 more lines)
- `Grep` `GPL|licen`
↳ docs/VOICE.md:23:| Pronunciation | espeak-ng through `espeakng-loader` | Phonemes for any word the lexicon lacks; GPL-3.0, loaded at run time |
  docs/VOICE.md:46:[Omitted long matching line]
  src/riverbend/voice/worker/espeak.py:6:instead of pulling in `phonemizer` and its dependencies. espeak-ng is licensed GPL-3.0; it is
- `Grep` `espeak|phonemizer|spike`
↳ pyproject.toml:14: "espeakng-loader>=0.2.4,<0.3",
  pyproject.toml:82:"tests/voice/test_espeak.py" = ["RUF001"]
  pyproject.toml:100:# sherpa-onnx and espeakng-loader ship no type stubs or py.typed marker. Each is imported in one
  … (1 more lines)
- `Grep` `espeak|Espeak|R-193|phonem`
↳ 17- PARAKEET_DIR,
  18- VAD_FILE,
  19- ModelPaths,
  … (30 more lines)
- `Grep` `espeak|R-193|pronunciation`
↳ 135- assert seen.count("audio_out") == 15
  136-
  137-
  … (11 more lines)
- `Grep` `phonem|espeak|Espeak|chunks|def synthesize`
↳ 16-import numpy as np
  17-
  18-from riverbend.voice.turns import FRAME_SAMPLES, SAMPLE_RATE
  … (55 more lines)
- `Grep` `@given|never raises|def test_.*(any|digit|empty|never)`
↳ 145:def test_no_digit_survives_rendering_of_any_seed_string() -> None:
  146- for text in strings(SEED):
  147- assert not re.search(r"\d", render_for_speech(text)), text
  … (36 more lines)
- `Grep` `GPL|espeak`
↳ 23:| Pronunciation | espeak-ng through `espeakng-loader` | Phonemes for any word the lexicon lacks; GPL-3.0, loaded at run time |
  44:[Omitted long matching line]
  46:[Omitted long matching line]
- `Glob` `{LICENSE*,COPYING*,NOTICE*,scripts/*spike*,scripts/*pron*,scripts/*phon*}`
↳ No files found
- `Grep` `omit|fail_under|fail-under|\[tool.coverage|include|voice_models|markers`
↳ 35-# The clinic's facts travel inside the wheel, so an installed `riverbend` works outside a clone.
  36-# data/seed.json stays the one source; this is a build-time copy, never edited by hand (R-56).
  37:[tool.hatch.build.targets.wheel.force-include]
  … (31 more lines)
- `Grep` `ESPEAK|Espeak|espeak`
↳ src/riverbend/voice/errors.py-5-# The worker exits with this code when the speech models are not on disk; the server reads it.
  src/riverbend/voice/errors.py-6-EXIT_MODELS_MISSING = 3
  src/riverbend/voice/errors.py:7:# ... and with this one when the pronunciation library (espeak-ng) cannot be loaded.
  … (37 more lines)
- `Grep` `def sayable`
↳ 262:def sayable(text: str) -> Phonemizer:
  263- """A phonemizer for tests: every word is known, so only what the renderer leaves matters."""
  264- return Phonemizer({}, frozenset(chr(code) for code in range(0x20, 0x400)), lambda _word: "x")
  … (8 more lines)
- `Grep` `def digits`
↳ 98:def digits(text: str) -> str:
  99- """Digit by digit ("zero one four")."""
  100- return " ".join(_DIGIT_WORDS[int(char)] for char in text if char.isdigit())
  … (6 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/VOICE.md`
↳ 40 ## What is said aloud (A-41, A-42, R-185, R-186, R-192, R-193)
  41 The speech engine has no English number handling and silently skips any word its lexicon lacks (its log says `OOV word skipped`): the live test heard "booked for PM PM", and names and many plurals…
  42
  … (7 more lines)
- `SubagentHandback` `I read the files and docs you named and did not run any tests. I could not check the claims about espeak-ng's behaviour on non-Latin input or on curly apostrop…`
↳ {"success":true,"message":"Report delivered to your caller."}
