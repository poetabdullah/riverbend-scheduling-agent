# Part 2, session 9: Review speech rendering and guard code

- Log: a subagent of the main session (principal-engineer-reviewer), converted from its own log
- First entry 2026-12-09 15:56 UTC; last entry 2026-12-09 16:01 UTC


## User — 2026-12-09 15:56 UTC

> Review these new/changed files in ~/Desktop/Coding/riverbend-scheduling-agent: src/riverbend/voice/rendering.py (renders times, dates, years, phone numbers, codes into spoken words), src/riverbend/voice/worker/lexicon.py (guard that rewrites words the TTS lexicon lacks), src/riverbend/voice/speech.py (sentence split), the changes in src/riverbend/voice/session.py (_say renders then splits) and src/riverbend/voice/worker/engines.py (SherpaKokoro uses the guard). Context: docs/ASSUMPTIONS.md A-41, docs/VOICE.md. Goal: no digit or symbol reaches the speech engine, nothing is silently dropped, and the numbers a patient hears are correct (a wrong time or date read aloud is a patient-safety defect in a scheduling assistant). Hunt for wrong renderings: regex ordering conflicts (phone vs code vs year vs 8-digit numbers; a time like '12:30' without AM/PM; '2026' as year vs quantity; '10 December' vs 'December 10'; 'May 5'; '1st'; numbers followed by 'th'), the _SPELLED_RUN pattern eating ordinary prose ('A, B, C, D, E, F' lists; 'one, two, three' with a capital letter), _CODE matching ordinary all-caps words, AM/PM misread (the word 'am'/'pm' in prose, '12 AM' meaning midnight), times where the agent writes 12:00 PM MST, large or odd numbers, negative numbers, decimals, performance (catastrophic regex backtracking on long input), and the guard: possessives, curly apostrophes, uppercase, inflection reduction producing a wrong word (e.g. 'details' -> 'detail' is fine but 'does' -> 'doe', 'was' -> 'wa', 'has' -> 'ha', 'this' -> 'thi', 'yes' -> 'ye', 'bus' -> 'bu' would be bad: check _bases and the known() gate; a word the lexicon lacks only), and whether the guard can ever produce text containing characters the engine skips. You may run read-only python snippets with 'uv run python -c' to try inputs. Report at most 7 blocker/major findings with the exact input and the wrong output.


## Assistant — 2026-12-09 15:56 UTC

- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/rendering.py`
↳ 1 """Render a reply for the ear: numbers, times, dates, phone numbers and codes become words (A-41).
  2
  3 The speech engine has no English number handling and silently drops what it cannot say, so
  … (195 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/lexicon.py`
↳ 1 """Never let the speech engine drop a word (A-41, R-186).
  2
  3 The engine looks every word up in a pronunciation lexicon and silently skips the ones it does not
  … (111 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/speech.py`
↳ 1 """Splitting a reply into pieces to speak. Rendering for the ear (codes, dates) comes later."""
  2
  3 from __future__ import annotations
  … (21 more lines)
- `Grep` `render_for_speech|guard_unknown_words|sentences\(|_say`
↳ src/riverbend/voice/rendering.py-177- spoken = f"{cardinal(int(match[1]))} dollars"
  src/riverbend/voice/rendering.py-178- return spoken + (f" and {cardinal(int(match[2]))} cents" if match[2] else "")
  src/riverbend/voice/rendering.py-179-
  … (85 more lines)
- `Grep` `CODE_ALPHABET|CODE_LENGTH|HANDOFF_REFERENCE_LENGTH`
↳ 22:CODE_ALPHABET = (
  25:CODE_LENGTH = 8
  26:CODE_ENTROPY_BITS = CODE_LENGTH * math.log2(len(CODE_ALPHABET)) # 40 bits (A-03)
  … (3 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/domain/verification.py`
↳ 18 from riverbend.domain.errors import SessionBlockedError, VerificationFailedError
  19 from riverbend.domain.types import Appointment, PatientIdentity
  20
  … (7 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/protocol.py`
↳ 1 """The speech-worker protocol, version 1 (A-33, R-163). One codec, used by both sides.
  2
  3 A frame is a 4-byte big-endian length N, then N bytes of body. The body is a 2-byte big-endian
  … (2 more lines)
- `Grep` `\d{3}[-. )]+\d{3,4}|\d:\d\d|[0-9]{4}`
↳ 6: "phone": "(303) 555-0142",
  12: "postalCode": "80000"
  19: "monday": { "open": "08:00", "close": "17:00" },
  … (6 more lines)
- `Grep` `A-41`
↳ 69:[Omitted long matching line]
- `Grep` `n't|can't|don't|let's|she's|we're`
↳ tests/voice/corpus.py:51: "That's right, what's the name? I'm sorry, I didn't catch that. Can you spell it?",
  tests/voice/test_lexicon_guard.py:58: "don't",
- `Grep` `MAX_TEXT_CHARS\s*[:=]`
↳ 22:MAX_TEXT_CHARS: Final = 2_000
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_lexicon_guard.py`
↳ 1 """The unknown-word guard (A-41, R-186): no word the lexicon lacks is left for the engine."""
  2
  3 from __future__ import annotations
  … (155 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/data/seed.json`
↳ 1 {
  2 "hospital": {
  3 "name": "Riverbend General Hospital",
  … (15 more lines)
- `Grep` `_say|render|sentences`
↳ 297: await first_browser.wait_for("reply") # four sentences are now queued in the worker
  356:def test_the_caller_hears_the_reply_rendered_for_the_ear_and_the_page_keeps_the_written_text() -> (
I could not run Python (no execution tool in this session), so every input below is traced by hand through the regexes. The lexicon findings assume the real Kokoro lexicon lacks the forms named, which I did not verify.

1. major | `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/rendering.py:53,114` | A colon time with no AM/PM is treated as a 24-hour clock, so hours 1 to 11 become "in the morning". Input "between 2:00 and 4:00 PM" gives "two o'clock in the morning and four o'clock in the afternoon". "open 8:00 to 5:00" gives "five o'clock in the morning", and "1:30" gives "one thirty in the morning". The patient hears a wrong time. | Fix: infer 24-hour only for hours 13 to 23 or a leading zero ("08:00", "00:30", as in the seed). For other hours with no meridiem, say the clock time with no part of the day, or inherit the meridiem of the next "AM/PM" in the same phrase.

2. major | `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/rendering.py:64-66,176,192` | `render_for_speech` is not total. `cardinal()` raises ValueError above 999,999. "$1,000,000" or "$2500000" (`_dollars`) and "1000000th" (`_ORDINAL`) raise inside `_say`. The reply is never spoken and the turn handler gets an unhandled exception. | Fix: fall back to `digits()` for large values in `_dollars` and `_ORDINAL`, and add a test that feeds `render_for_speech` arbitrary digit strings.

3. major | `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/lexicon.py:74-80` | Contractions the lexicon lacks are split at the apostrophe, and the parts lose their meaning. The docstring says "that's" is already missing, so other contractions probably are too. "can't" becomes "can t" (the patient hears "can", the opposite meaning). "I'll" becomes "i L L", "isn't" becomes "I S N t", "she's" and "let's" become "she" and "let". Only `_IS_CONTRACTIONS` is handled. | Fix: add an explicit map for n't (can't becomes "cannot", won't becomes "will not", the rest become "X not"), 'll, 're, 've, 'd, 'm and the pronoun 's. Add a real-model test over the common contractions.

4. major | `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/worker/lexicon.py:99,106` | `tidy` blanket-replaces every character outside its allow-list with a space, which silently drops information (R-186). "Arrive <5 minutes early" or "-5" becomes "5 minutes" and "five", losing the sign and the comparator. "15+ minutes" loses the plus. A name read back as "José" or "Zoë" becomes "Jos" or "Zo", then "J O S". | Fix: map `< > + - − ~ ° # @` to words in `rendering.py` (before NUMBER, because `\b` and digits interact). For non-ASCII letters, transliterate (NFKD) or spell them, and fail loudly in a test if `tidy` deletes a letter or digit.

5. major | `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/rendering.py:196` | Numeric dates and ISO strings fall through to `_NUMBER` and sound like unrelated numbers. "12/10/2026" becomes "twelve ten twenty twenty six", with no month and no day order. "2026-12-10" becomes "twenty twenty six twelve ten". "2026-12-10T15:30:00-07:00" gives "...00-seven o'clock in the morning", because `_TIME_24H` matches "07:00" inside the offset. That is a wrong date read aloud if the agent ever echoes tool output. | Fix: add `_ISO_DATE`, `_ISO_DATETIME` and `m/d/y` rules (the last with a fixed US order) ahead of `_NUMBER`, or state in A-41 that the prompt forbids them and add an eval for it.

6. major | `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/rendering.py:50` | `_SPELLED_RUN` has no leading boundary and accepts any capital letter as an item, so it over-extends. "Your code is S, G, P, M, H, B, one, zero, A reminder will follow" reads the article "A" as a ninth code character, "A as in Alpha". A code read back wrong sends the patient away with a wrong code. Without a start guard it can also begin mid-word: in "ABC, D, E, F, G, H" the match starts at "C" and leaves "AB" unrendered. | Fix: add `(?<![A-Za-z0-9])` at the start. Cap the run at CODE_LENGTH items, or only treat it as a code when the item count is 6 to 8 and the run follows a cue like "code". Never treat "A" or "I" as an item unless the run is exactly code-shaped.

7. major | `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/speech.py:19` | `part.rfind(" ", 0, MAX_TEXT_CHARS) or MAX_TEXT_CHARS` never reaches the fallback, because `rfind` returns -1, which is truthy. A segment over 2,000 characters with no space (a URL, or garbage from the model) is cut at `part[:-1]`. The piece is still over the protocol limit and the Synthesize message is rejected. | Fix: `cut = part.rfind(" ", 0, MAX_TEXT_CHARS); if cut <= 0: cut = MAX_TEXT_CHARS`, plus a unit test with a spaceless 2,500-character string.

Checked and fine by hand:
- AM/PM and "12 AM" meaning midnight.
- "12:00 PM MST" gives "twelve noon Mountain Time".
- "10 December" vs "December 10", "May 5", "1st", and "May 2026" (no day match).
- Year vs quantity.
- Phone "(303) 555-0142" before CODE and NUMBER.
- No catastrophic backtracking, only O(n) to mild O(n²).
- The guard cannot emit digits or skipped characters. Its output is only A-Za-z, apostrophes and the allowed punctuation `,.?!;:-`.
- `_bases` only runs when the word is already absent from the lexicon, so "does", "was", "has", "this", "yes" and "bus" are safe.

- `SubagentHandback` `I could not run Python (no execution tool in this session), so every input below is traced by hand through the regexes. The lexicon findings assume the real Ko…`
↳ {"success":true,"message":"Report delivered to your caller."}
