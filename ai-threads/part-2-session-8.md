# Part 2, session 8: Review affirmation gate change

- Log: a subagent of the main session (principal-engineer-reviewer), converted from its own log
- First entry 2026-12-09 15:16 UTC; last entry 2026-12-09 15:18 UTC


## User — 2026-12-09 15:16 UTC

> Review /private/tmp/claude-501/s/497372253845/scratchpad/021.diff (repo ~/Desktop/Coding/riverbend-scheduling-agent; read src/riverbend/domain/affirmation.py in full). It loosens the yes-gate that stands between a spoken word and a booking change (R-28, R-31, R-106): it now accepts a leading "please" before an allowed phrase, "okay", "alright", "all right" as phrases, and a bare "right" as the whole reply. Try hard to find inputs that are now accepted but should not be (a hedge, a negation, a change, a question, a new time or date, a restatement of the wrong action), and inputs that are still wrongly refused when the recogniser writes a normal spoken yes (the recogniser writes "okay" as "Okay.", "that's right" as "Right.", "yes please" as "Yes, please."). Consider: "alright then", "all right, but", "please", "please don't", "okay so", "okay what", "right.", "right!", "alright.", "yes alright", "okay okay", "please do not", "please go", "right right", text with curly apostrophes, uppercase, extra punctuation, unicode spaces. Run no commands except read-only ones; you may reason from the code. Report at most 5 blocker/major findings, each with the exact input string and the code line that decides it.


## Assistant — 2026-12-09 15:16 UTC

- `Read` `/private/tmp/claude-501/s/497372253845/scratchpad/021.diff`
↳ 1 diff --git a/src/riverbend/domain/affirmation.py b/src/riverbend/domain/affirmation.py
  2 index 869fdcd..d89ea85 100644
  3 --- a/src/riverbend/domain/affirmation.py
  … (88 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/domain/affirmation.py`
↳ 1 """is_explicit_affirmation (R-31, R-106): deliberately conservative, and code rather than the model.
  2
  3 A false yes books or cancels the wrong thing; a false no costs one more question (A-04).
  … (112 more lines)
major | affirmation.py:93 (with "correct"/"confirm" at :14-15) | The new `please` prefix lets the verbs "correct" and "confirm" pass as a yes, because the rest only has to be filler. | Input `"Please correct that"` normalises to `please correct that`. Line 93 strips `please`, `_strip_phrase` matches `correct`, and `that` is filler, so it returns True. `"please correct it"`, `"please correct this for me"` and `"please correct me"` pass the same way. A patient asking to fix the read-back commits it. Unprefixed `"correct it"` already passed. | Allow the `please` prefix only before "go ahead", and let "correct" and "confirm" end the reply (or be followed only by thanks). Add these inputs to REJECTED.

major | affirmation.py:112-114 (FILLER at :58) | A phrase followed by only dangling function words passes, and the new "okay", "alright" and `please` entries widen this. | `"Alright, for"`, `"okay do"`, `"okay, that"`, `"okay you"` and `"ok for now"` return True. The first four are cut-off utterances from a voice endpointer (the rest of the sentence arrives as the next turn, e.g. "…that's the wrong doctor"), and "for now" is a hedge. Each one commits against a payload the patient hasn't agreed to. | Accept a non-empty rest only if it is `please`/`thanks`/`thank you`, or an action verb for the pending action with an optional `it`/`that`. Drop `for`, `you`, `this`, `now` and bare `do`.

major | affirmation.py:71-72 | `_normalise` strips only `. , ! ; :`, so other punctuation a recogniser emits makes a normal yes miss the allowlist. This is the same class of failure the change is meant to fix. | `"Okay…"` (U+2026), `"Okay - go ahead"`, `"Yes — please"`, `"“Okay.”"` and `"O.K."` (becomes `o k`) all return False. Each stays refused, so the patient is asked again every turn. | Map U+2026, dashes, quotes, parentheses and in-word dots to spaces before collapsing (drop the dots in "o.k."). I can't check what the recogniser actually writes, so this is an assumption.

major | affirmation.py:107 (:27) | "right" is accepted only when it is the whole reply. It can't combine with any other yes token, although A-38 says the recogniser produces it from "that's right". | `"Yes, right."`, `"Okay, right."`, `"Right, yes."`, `"Right, thanks."`, `"right right"` and `"Right, go ahead."` all return False, because `right` is not in ALLOWED_PHRASES and `_split_leading_phrases` returns count 0. | Move "right" into ALLOWED_PHRASES with a rule that nothing may follow it except `please`, `thanks` or another phrase. Keep "right now" and "right then" rejected.

I checked these and found no bug:
- Hedges and negations: `"please"`, `"please don't"`, `"please do not"`, `"please do nothing"` and `"right now"` all return False. So do `"alright then"`, `"all right, but"`, `"okay so"` and `"okay what"`.
- Changes: dates, times and `"?"` inputs return False.
- Prefix: `"please please go ahead"` returns False.
- Unicode and case: curly apostrophes, uppercase and unicode spaces are handled.

- `SubagentHandback` `major | ~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/domain/affirmation.py:93 (with "correct"/"confirm" at :14-15) | The new `please` pre…`
↳ {"success":true,"message":"Report delivered to your caller."}
