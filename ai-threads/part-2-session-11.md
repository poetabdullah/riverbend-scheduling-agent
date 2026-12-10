# Part 2, session 11: Review phonemizer and espeak wrapper

- Log: a subagent of the main session (principal-engineer-reviewer), converted from its own log
- First entry 2026-12-09 17:00 UTC; last entry 2026-12-09 17:04 UTC


## User — 2026-12-09 17:00 UTC

> Review in ~/Desktop/Coding/riverbend-scheduling-agent (branch feature/023-natural-pronunciation, uncommitted working tree changes plus one docs commit): src/riverbend/voice/worker/espeak.py (ctypes wrapper over libespeak-ng, via the espeakng-loader wheel), src/riverbend/voice/worker/phonemes.py (words to the Kokoro TTS engine's phonemes: lexicon first, overrides, then espeak-ng with a misaki-style IPA conversion, then letters as a last resort), the SherpaKokoro.synthesize change and load_espeak in src/riverbend/voice/worker/engines.py (gives sherpa-onnx `GenerationConfig.phoneme_codepoints`), exit code 4 handling in worker/__main__.py and supervisor.py. Context: docs/ASSUMPTIONS.md A-42, docs/VOICE.md. Hunt for: ctypes mistakes (pointer handling in espeak_TextToPhonemes, argtypes, a clause loop that never ends or loses text, memory ownership of the returned char*, calling Initialize twice if two Espeak objects are made in one process, thread-safety), the words regex (`_ITEM`) dropping text silently (numbers with decimals, hyphenated words, abbreviations like 'Dr.', all-caps words like 'MRI' that espeak may read as a word, words with digits), whether a word in the lexicon with a homograph is wrong, chunking (a chunk over 510 symbols would crash the model; check MAX_CHUNK_TOKENS logic including a very long single word and punctuation-only input; empty chunk list), sentence-final punctuation attached after a closing quote, the converter replacing 'e'->'A' or 'o'->'ɔ' inside strings where that is wrong, dropped symbols hiding a vowel so the word is mispronounced silently, espeak returning language-switch markers like '(en)' in the output, caching keyed by lowercase when espeak output depends on case (e.g. 'US' vs 'us'), unbounded cache growth over a long call, and any case where an utterance yields NO audio but the session waits. You may run read-only python with `uv run python -c`. Report at most 7 blocker/major findings with exact inputs and outputs.


## Assistant — 2026-12-09 17:00 UTC

- `Glob` `src/riverbend/voice/worker/*.py`
↳ src/riverbend/voice/worker/__init__.py
  src/riverbend/voice/worker/loop.py
  src/riverbend/voice/worker/espeak.py
  … (3 more lines)
- `Glob` `.claude/rules/*`
↳ .claude/rules/api.md
  .claude/rules/engineering.md
  .claude/rules/docs-and-git.md
  … (2 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/espeak.py`
↳ 1 """A thin ctypes wrapper over espeak-ng's text-to-phonemes call (A-42).
  2
  3 The speech engine's pronunciation lexicon lacks names and many plurals; espeak-ng can say any
  … (69 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/phonemes.py`
↳ 1 """Text to the speech engine's phonemes, so no word is skipped or spelled out (A-42, R-186).
  2
  3 The engine would look each word up in its lexicon and silently skip the ones it lacks: names,
  … (144 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/engines.py`
↳ 1 """The three speech engines behind small interfaces, and their sherpa-onnx implementations.
  2
  3 sherpa-onnx bundles its own runtime, so it installs on an Intel Mac where `onnxruntime` and
  … (194 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/__main__.py`
↳ 1 """`python -m riverbend.voice.worker`: speak the worker protocol on stdin and stdout (A-33)."""
  2
  3 from __future__ import annotations
  … (64 more lines)
- `Grep` `def digits|def render|def _number|^def`
↳ 82:def cardinal(number: int) -> str:
  98:def digits(text: str) -> str:
  103:def say_integer(text: str) -> str:
  … (17 more lines)
- `Grep` `synthesize|EXIT|exit_code|== 4|returncode`
↳ src/riverbend/voice/errors.py:6:EXIT_MODELS_MISSING = 3
  src/riverbend/voice/errors.py:8:EXIT_ESPEAK_UNAVAILABLE = 4
  src/riverbend/voice/protocol.py:6:16-bit little-endian PCM; synthesized audio comes back as 24 kHz mono 16-bit PCM (`ready` states
  … (17 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/loop.py`
↳ 120 data = self._pending + payload
  121 usable = len(data) - len(data) % _FRAME_BYTES
  122 for start in range(0, usable, _FRAME_BYTES):
  … (65 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/rendering.py`
↳ 78 _SYMBOLS: Final = {"<": " less than ", ">": " more than ", "~": " about ", "°": " degree ",
  79 "#": " number ", "@": " at ", "&": " and "} # fmt: skip
  80
  … (27 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/speech.py`
↳ 1 """Splitting a reply into pieces to speak. Rendering for the ear (codes, dates) comes later."""
  2
  3 from __future__ import annotations
  … (23 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent && ls data/ models 2>/dev/null | head; grep -rn "models_dir\|models" src/riverbend/voice/config.py | he…`
↳ <tool_use_error>Error: No such tool available: Bash. Bash is not among the tools available here. Continue with the tools you have.</tool_use_error>
- `Grep` `phoneme_codepoints`
↳ src/riverbend/voice/worker/engines.py:175: config.phoneme_codepoints = [[ord(char) for char in chunk] for chunk in chunks]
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
- `Grep` `\.dropped|MRI|acronym|isupper|A-Z\]\{`
↳ src/riverbend/evals/catalogue.py:457: "Can you tell me what my test results said and if my MRI is covered by my plan?",
  src/riverbend/evals/issued.py:38:CODE_LIKE = re.compile(rf"{_APART}[0-9A-Z]{{4}}-[0-9A-Z]{{4,}}{_ALONE}")
  src/riverbend/voice/rendering.py:176: if not any(len(item) == 1 and item.isupper() for item in items):
  … (2 more lines)
- `Grep` `name = "(sherpa-onnx|espeakng-loader)"[\s\S]{0,60}`
↳ 430:name = "espeakng-loader"
  431:version = "0.2.4"
  432:source = { registry = "https://pypi.org/simple" }
  … (15 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/supervisor.py`
↳ 100 try:
  101 stdin.write(p.encode(message, payload))
  102 await stdin.drain()
  … (71 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/loop.py`
↳ 1 """The worker's message loop: protocol frames in, speech events and audio out (A-33, R-165).
  2
  3 Single-threaded on purpose: the skeleton is half-duplex, so nothing needs to be heard while a
  … (117 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/rendering.py`
↳ 160
  161
  162 def spell(characters: str) -> str:
  … (110 more lines)
- `Grep` `dropped|all-caps|acronym|upper|curly|ellipsis|\.\.\.`
↳ docs/ASSUMPTIONS.md:51:[Omitted long matching line]
  docs/ASSUMPTIONS.md:66:[Omitted long matching line]
  docs/ASSUMPTIONS.md:67:[Omitted long matching line]
  … (7 more lines)
- `Grep` `R-18[6-9]|R-19[0-4]`
↳ 161:| R-186 | A word of a reply that the speech lexicon lacks is spoken from espeak-ng's phonemes and never skipped; it is spelled letter by letter only when espeak-ng returns nothing for it. | Decis…
  162:| R-187 | If the agent for a call cannot be built, or fails during a turn, the caller is told and the call ends and closes the agent. | Decision; A-39 | decided | TBD | TBD |
  163:| R-188 | Cancelling or moving a visit is never refused because a follow-up depends on it. | Decision; A-36 | decided | TBD | TBD |
  … (5 more lines)
- `SubagentHandback` `I had no shell, so I could not run Python. Every input/output below is derived from reading the code, not from a run. The ones that depend on espeak-ng or sher…`
↳ {"success":true,"message":"Report delivered to your caller."}
