# Part 2, session 17: Review lifecycle policy and session wiring

- Log: a subagent of the main session (principal-engineer-reviewer), converted from its own log
- First entry 2026-12-10 13:31 UTC; last entry 2026-12-10 13:33 UTC


## User — 2026-12-10 13:31 UTC

> Review, in ~/Desktop/Coding/riverbend-scheduling-agent (branch feature/026-silence-closing-and-abuse, uncommitted working tree): src/riverbend/voice/lifecycle.py (new, pure policy: closing phrase, abuse, classify, fixed lines), and the changes in src/riverbend/voice/session.py (`_without_the_model`, the silence clock `_arm_silence/_disarm_silence/_after_silence`, `_start_turn`, `_transcript_while_listening` too-long branch, `_on_speech_start`, `_on_turn_discarded`, `_false_interruption`, `_listen_again`, `_begin_reply` / `_say`), plus server.py/main.py plumbing of `max_utterance_ms` and agent/events.py. Design: docs/ASSUMPTIONS.md A-39 and A-44; docs/VOICE.md 'How a call ends, and silence'. The session already has an interruption design (A-43) — do not re-review that.
>
> Hunt for: (1) FALSE HANG-UPS, the worst failure: any utterance a patient could plausibly say mid-booking that `is_closing_phrase` or `is_abusive` would match (try many: 'thanks that's all the slots?', 'hang up the old booking', 'that is all I can do on Tuesday', 'bye' as part of a name, 'we are done with the form'), and abuse regexes matching ordinary frustration or names ('you're useless' when the patient means the system's earlier answer? decide if that is intended), and 'shut up' inside quoted speech. Also false NEGATIVES that matter little. (2) races in the silence clock: `_after_silence` firing while a transcript is arriving; `_silence_task` set to None then `_say` -> `_begin_reply` -> `_disarm_silence`; a second `_arm_silence` while the first task is mid-`_say`; the clock armed in `_listen_again` when the call has ended (state ENDED) or while a hang-up is pending (`_hang_up_after_playback`); the clock firing during `end()`; tasks left in `_tasks` after cancellation; exceptions inside `_after_silence` swallowed silently (it is an `ensure_future` with no done-callback that logs). (3) `_start_turn` ordering: closing/abuse checked after the offered-code branch merges held text, so held text could turn a normal utterance into a closing phrase or abuse (e.g. held 'thanks' + 'bye'); `self._reprompted = False` reset even for goodbye/abuse turns; abuse counter never reset; the 'no' substitution when a read-back is pending also applies to a closing phrase merged with other text? (4) the too-long branch: `message.audio_ms >= max_utterance_ms` also true for push-to-talk long holds; transcript sent but then `_say(TOO_LONG)` with the state LISTENING -> is the clock re-armed after the line (via `_after_playback` -> `_listen_again`)? Is a pending read-back or an offered code affected by a too-long utterance? (5) privacy: events `note(...)` carry no text; any place the patient's words could reach logs. (6) code shape: functions over 40 lines, dead code, a comment that overclaims. Give exact scenarios (state, event order, result). You may run read-only python with `uv run python -c`. At most 7 blocker/major findings.


## Assistant — 2026-12-10 13:31 UTC

- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/lifecycle.py`
↳ 1 """How a call ends and what the voice layer says without the model (A-39, A-44, R-176 to R-179).
  2
  3 Pure functions and fixed lines. A closing phrase, abuse and silence are decided here from the
  … (130 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/voice/session.py`
↳ 1 """One phone-style call: the browser, the speech worker and the agent core, joined (R-166).
  2
  3 The microphone is always open (R-167). States: LISTENING (waiting for the patient), THINKING (a
  … (635 more lines)
- `Glob` `.claude/rules/*.md`
↳ .claude/rules/api.md
  .claude/rules/engineering.md
  .claude/rules/docs-and-git.md
  … (2 more lines)
- `Grep` `def check_safety`
↳ 49:def check_safety(text: str) -> SafetyKind | None:
  50- folded = text.casefold().replace("\u2019", "'")
  51- if _SELF_HARM.search(folded):
  … (8 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent && uv run python -c " from riverbend.voice.lifecycle import * for t in ['no thanks','Thanks, that is al…`
↳ <tool_use_error>Error: No such tool available: Bash. Bash is not among the tools available here. Continue with the tools you have.</tool_use_error>
- `Grep` `A-44|A-39`
↳ 67:[Omitted long matching line]
  68-[Omitted long context line]
  69-[Omitted long context line]
  … (3 more lines)
- `Grep` `R-17[6-9]`
↳ 151:| R-176 | A turn that is only a closing phrase gets one fixed goodbye with no model call and the server ends the call after it has played, unless a read-back is pending, in which case it counts a…
  152:| R-177 | Abusive language from a fixed list gets a fixed warning the first time, and the second time a fixed closing line and the end of the call, with no model call. | Decision; A-39 | decided …
  153:| R-178 | After 8 seconds of silence while listening the assistant reprompts once, and after 20 more it says goodbye and ends the call. | Decision; A-39 | decided | voice/lifecycle.py; voice/sess…
  … (1 more lines)
- `Grep` `is_explicit_affirmation|def note|def interrupt|def has_pending|following_turn|turns_since|_pending\b`
↳ 4:runs first, a commit needs a following user turn that passes is_explicit_affirmation, and
  37:from riverbend.domain.affirmation import is_explicit_affirmation
  138: def interrupt(self) -> Pending | None:
  … (3 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/agent/orchestrator.py`
↳ 130 if has_markdown(reply):
  131 self.events.record(REPLY_HAS_MARKDOWN, state.session_id)
  132 if over_length_target(reply):
  … (107 more lines)
- `SubagentHandback` `I could not run Python here because no shell tool was available. The matching results below come from reading `lifecycle.py`, not from running it. blocker | se…`
↳ {"success":true,"message":"Report delivered to your caller."}
