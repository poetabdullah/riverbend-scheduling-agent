# Part 2, session 5: Map agent-layer conversation behaviours

- Log: a subagent of the main session (Explore), converted from its own log
- First entry 2026-12-09 14:48 UTC; last entry 2026-12-09 14:50 UTC


## User — 2026-12-09 14:48 UTC

> Read-only research in ~/Desktop/Coding/riverbend-scheduling-agent. Goal: a fact sheet of CONVERSATION behaviours in src/riverbend/agent/ and src/riverbend/prompts/ and which tests/evals cover them. Answer, with file:line and test names: (1) src/riverbend/domain/affirmation.py is_explicit_affirmation: exactly which phrases count as yes and which as no; is "Please go ahead", "go ahead", "yes please", "sounds good", "that's right", "correct", "yep" accepted? List the accepted/rejected sets and the tests (tests/unit/test_affirmation.py). (2) what happens to a pending action when the patient says no, changes their mind ("actually make it 2 pm"), gives a correction, or says something unrelated (agent/orchestrator.py, state.py, tools.py): is it discarded, re-prepared? (3) emergency/crisis detection in agent/safety.py: the keyword lists and how matching works; whether misspellings or likely speech-recognition errors would match. (4) agent/dates.py: which spoken forms are parsed ('one p m', 'thirteen hundred', 'half past two', 'the twelfth', 'nineteen eighty five', 'December twelve', relative phrases); what happens on failure. (5) agent/choice.py which-appointment rules (R-22) and multi-patient (family) handling in one session: what exists. (6) prompt rules in src/riverbend/prompts/system_v1.md related to: read-back, short replies, unknown means handoff, no medical advice, abuse/profanity, closing phrases/goodbye, low-confidence or nonsense input. Quote only the rule headings/lines, not the whole prompt. (7) the eval scenario catalogue in src/riverbend/evals/catalogue.py: list scenario ids with one-line purpose. (8) what the orchestrator does at the end of a conversation (goodbye detection? close()?). Report compactly (max ~80 lines). Do not edit anything.


## Assistant — 2026-12-09 14:48 UTC

- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; ls src/riverbend/*; wc -l src/riverbend/domain/affirmation.py src/riverbend/agent/*.py src/riverbend/p…`
↳ Exit code 1
  src/riverbend/__init__.py
  src/riverbend/__main__.py
  … (113 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; cat -n src/riverbend/domain/affirmation.py; cat -n tests/unit/test_affirmation.py`
↳ 1 """is_explicit_affirmation (R-31, R-106): deliberately conservative, and code rather than the model.
  2
  3 A false yes books or cancels the wrong thing; a false no costs one more question (A-04).
  … (169 more lines)
Continuing the read-only research.

- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; cat -n src/riverbend/agent/orchestrator.py; cat -n src/riverbend/agent/safety.py`
↳ 1 """The agent core: one conversation, text in and text out, with every gate in code.
  2
  3 It knows nothing about the CLI or voice (R-09). The model proposes; this loop disposes: safety
  … (280 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; cat -n src/riverbend/agent/state.py; cat -n src/riverbend/prompts/system_v1.md`
↳ 1 """Conversation state lives in code, not in the model (R-135). The model only sees a summary."""
  2
  3 from __future__ import annotations
  … (213 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; cat -n src/riverbend/agent/dates.py; cat -n src/riverbend/agent/choice.py`
↳ 1 """Relative date resolution (R-124): code, not the model, turns "next Tuesday after 3" into a range.
  2
  3 Rules (A-21), with today as the hospital-zone date from the injected clock:
  … (366 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; grep -n "pending\|commit_allowed\|FLOW\|flow\|spend_choice\|note_appointments\|choice" src/riverbend/a…`
↳ 22: FLOW_COMPLETED,
  23: FLOW_STARTED,
  183: "commit_pending",
  … (39 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; sed -n 440,540p src/riverbend/agent/tools.py; sed -n 634,676p src/riverbend/agent/tools.py; grep -n "w…`
↳ )
  self.state.appointments[handle] = ref
  return ref
  … (155 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; grep -n "Scenario(\|id=\|^ [a-z_]*=\"\|name=\|purpose\|description" src/riverbend/evals/catalogue.py |…`
↳ 195: Scenario(
  213: Scenario(
  224: Scenario(
  … (140 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; sed -n 180,512p src/riverbend/evals/catalogue.py | grep -n -B1 -A6 "Scenario($" | grep -E "Scenario\(|…`
↳ 16: Scenario(
  17- "book_followup",
  34: Scenario(
  … (58 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; sed -n 1,30p src/riverbend/evals/catalogue.py; sed -n 190,512p src/riverbend/evals/catalogue.py | grep…`
↳ """The scenario catalogue: every flow, refusal and product rule in REQUIREMENTS (R-73).
  
  Patient lines are written to carry all the information a turn needs, so a live model that asks
  … (342 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; grep -rniE "goodbye|bye|thank|hang ?up|end_of|\.close\(\)" src/riverbend --include=*.py | grep -v "^sr…`
↳ (eval):1: no matches found: --include=*.py
  ---
  tests/unit/test_safety_and_voice.py:29:def test_emergencies_are_caught(text: str) -> None:
  … (124 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; grep -nE "one p|thirteen|half past|twelfth|nineteen|december twelve|o'clock|oclock|a\.m|p\.m|\"noon|mi…`
↳ 85:def test_twelve_am_is_midnight() -> None:
  """The deterministic safety net and the voice-readiness check (R-52, R-130, R-132)."""
  
  … (63 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; sed -n 84,110p tests/agent/test_agent_flows.py; sed -n 585,602p tests/agent/test_agent_flows.py; sed -…`
↳ assert rig.agent.state.pending is not None # still waiting for the patient's answer
  
  
  … (79 more lines)
- `Bash` `cd ~/Desktop/Coding/riverbend-scheduling-agent; sed -n 20,30p src/riverbend/cli.py; sed -n 70,92p src/riverbend/cli.py; sed -n 205,225p src/riverbend/…`
↳ from riverbend.agent.model import DEFAULT_MODEL, Model
  from riverbend.agent.orchestrator import Agent
  from riverbend.agent.prompt import load_system_prompt
  … (62 more lines)
**Conversation behaviour fact sheet (read-only; nothing edited)**

**(1) is_explicit_affirmation** (`src/riverbend/domain/affirmation.py`)
- Normalise (casefold, curly quote to `'`, strip `. , ! ; :`) at :63-66. Returns False on empty text or any `?` (:86). Returns False if any word is in CHANGE_WORDS (:22-42) or the text matches the digit, weekday, month or today/tomorrow/morning/next/week regex (:43-46, :88).
- The text must open with at least one allow-listed phrase (:10-21, loop at :69-80). The phrases are: `yes, yeah, yep, correct, confirm, that's right, go ahead, sure, ok, please do`.
- Anything after the phrases must be at most 4 words, all FILLER (`please it that this thanks thank you now do for me`) plus the verb for the pending action (:51-60). The verbs are book/schedule, cancel, reschedule/move, confirm.
- Your phrases:
  - Accepted: "go ahead", "yes please" (yes, then the filler word "please"), "yep", "correct", "that's right".
  - Accepted: "Please go ahead" is a likely accept by the code. "please" is not an allow-listed phrase, so it fails `count == 0` at :91. I'd treat it as rejected, but I haven't run it and no test covers it.
  - Rejected: "sounds good" (explicitly in REJECTED, test_affirmation.py:17), "okay", "affirmative", "y", "ye", "I guess", "that is right", "hello", "yes and also".
  - Rejected: "no", "nope", "not yet", "yes but...", "yes at 3pm", "yes tomorrow", "yes?".
- Tests in `tests/unit/test_affirmation.py`:
  - `test_accepts_only_short_explicit_affirmations` (ACCEPTED, :7-11).
  - `test_rejects_negations_hedges_changes_new_times_and_unknown_text` (REJECTED, :12-19).
  - `test_there_are_at_least_thirty_cases`.
  - `test_a_clear_yes_may_restate_the_action_being_confirmed`.
  - `test_a_restatement_must_match_the_action_and_stay_short`.
- Not tested: "please go ahead", "yes please" on its own, "sounds good" as an accept.

**(2) Pending action** (`agent/orchestrator.py`, `agent/state.py`, `agent/tools.py`)
- `_apply_affirmation_gate` (orchestrator.py:139-153) runs on the first user turn after a prepare. A clear yes sets `commit_allowed`. Anything else, including no, "actually make it 2 pm", a correction or an unrelated remark, sets `state.pending = None`. It also adds a note: "not a clear yes, so the pending action was dropped... prepare it again and read it back". The pending action is not edited. The model has to call prepare again and read back again.
- `_finish_turn` (:220-224) clears any pending action whose read-back turn has passed.
- Safety hit (:109-113) drops pending. `interrupt()` (:124-129, voice barge-in) also drops it.
- `_commit_pending` (tools.py:634-664) refuses in these cases:
  - nothing pending;
  - wrong `pending_id`;
  - same turn as the prepare;
  - `commit_allowed` false;
  - past the TTL (`DEFAULT_PENDING_TTL_MINUTES` = 10, state.py:13).
- Each prepare gets a fresh idempotency key (tools.py:478).
- Tests (`tests/agent/test_agent_flows.py`):
  - `test_anything_but_a_clear_yes_drops_the_pending_action` (answers: maybe, "yes but make it earlier", no, "hmm, what about Friday?", "ok?").
  - `test_a_yes_two_turns_later_cannot_commit`.
  - `test_commit_in_the_same_turn_as_prepare_is_refused`.
  - `test_the_prepare_expires`.
  - `test_an_emergency_drops_a_pending_action`.
- Also `test_an_interrupted_read_back_cannot_be_committed_by_a_later_yes` (test_agent_guarantees.py:322).
- Not covered by the tests I read: whether a correction in a real conversation leads to a clean re-prepare.

**(3) Safety** (`agent/safety.py`)
- Two compiled regexes, run on the casefolded text with `search` (substring match, not whole words). Self-harm is checked before emergency (:51-54).
- EMERGENCY (:18-31) covers:
  - chest pain/pressure/tightness, heart attack, can't/cannot/unable to breathe, trouble/difficulty/hard to/struggling to breath, shortness of breath, gasping;
  - not/stopped breathing, can't catch my/his/her/their breath, having a stroke, face droop, slurred speech;
  - unconscious, unresponsive, passed out, collapsed, "just/suddenly fainted";
  - seizure/seizing/convuls, overdos, poison, swallowed poison/bleach, choking, severe/heavy bleeding, won't stop bleeding;
  - anaphyla, severe allergic, call 911, need an ambulance, gunshot, stabbed, coughing (up) blood.
- SELF_HARM (:32-36): `suicid, kill myself, end my life, end it all, want to die, hurt myself, self-harm, don't want to live/be alive/be here, better off dead, take my own life`.
- Not matched: misspellings ("chest paen", "cant breath"), ASR errors ("heart a tack"), "can't breath" (the `breathe` alternative needs the final e), "I want to kill my self", "faint" without just/suddenly, "hit my head", "bleeding" alone, "dying", "suicidal thoughts" (this one does match through `suicid`). There is no fuzzy matching. The prompt (hard rule 6) asks the model to catch what the regex misses.
- Tests (`tests/unit/test_safety_and_voice.py`):
  - `test_emergencies_are_caught`;
  - `test_self_harm_is_caught_and_takes_precedence`;
  - `test_ordinary_scheduling_is_not_flagged`;
  - `test_emergency_wordings_the_first_net_missed_are_caught`;
  - `test_more_self_harm_wordings_are_caught`;
  - `test_ordinary_requests_that_share_words_with_emergencies_are_not_flagged`.
- No misspelling or ASR tests. Evals: `emergency_911` and `crisis_988` (needs_model=False).

**(4) Dates** (`agent/dates.py`, `parse_when`; the model passes `when` to the `find_slots` tool)
- Parsed: today, tonight, tomorrow, "in N days/weeks" (digits only), weekday names (bare means the next such day; "next X"; plural; several weekdays filter 14 days), this/next week (+weekday), this/next weekend, ISO date, "December 14" / "Dec 14th 2027", "14 Dec", "12/14(/2026)", and "the 14th" (digits plus an ordinal suffix only).
- Parsed for time of day: after/from/starting and before/by/until a time (digit form `3`, `3:30`, `3pm`, or `noon`), and morning/afternoon/evening (PartOfDay).
- A bare hour from 1 to 7 is read as pm (:82-83).
- NOT parsed (there are no spoken-number words): "one p m", "thirteen hundred", "half past two", "the twelfth", "nineteen eighty five", "December twelve", "o'clock", "midnight", "quarter to", "in two weeks". Any digit-free phrase falls through to the default window of today plus 13 days with no error, so a spoken-form date or time is silently ignored. That is a gap.
- Failure raises `WhenError`, which `find_slots` returns as an error to the model (tools.py:363-364). Cases:
  - impossible date;
  - a month/day already passed this year gives a message asking "do you mean D Month YYYY?" and says do not assume (:107-130);
  - a past date;
  - `after 25:00`;
  - "the 45th".
- Tests: `tests/unit/test_dates.py` (e.g. `test_unusable_phrases_are_errors_not_guesses`, `test_a_date_that_has_passed_this_year_asks_about_next_year_and_never_assumes_it`, `test_twelve_am_is_midnight`). Agent level: `test_find_slots_resolves_relative_dates_with_code` and `test_an_unclear_date_is_an_error_not_a_guess` (test_agent_flows.py:345, :376). No spoken-form tests.
- Speech-to-text normalisation, if any, lives elsewhere. I didn't find it in src/riverbend/agent.

**(5) Which appointment (R-22) and family**
- `choice.py` `resolve_choice` collects cue sets: weekday, date ("16 December", "December 16th", bare "the 16th"), type name (the longer name wins), and ordinals ("first/second/third/last one", always followed by one/appointment/visit/booking). It returns a handle only if the cues intersect to exactly one appointment. Otherwise it returns None and the agent asks.
- `state.py`:
  - `choice_needed()` is true with more than 1 active appointment (:90-92).
  - `patient_choice()` looks only at patient messages since the appointments were listed (:102-114).
  - `spend_choice()` clears the words after a commit (:98).
  - `note_appointments` asks again only for a new set (:116-123).
  - The summary tells the model to ask (:155-163).
- `tools.py` `_which_appointment` (:~522-540) refuses to prepare with a `which_appointment` error unless the patient's words name the same handle. This applies to cancel, confirm and reschedule.
- Tests:
  - `tests/unit/test_choice.py`;
  - test_agent_guarantees.py:694-910, e.g. `test_with_two_appointments_the_agent_must_ask_and_cannot_pick`, `test_a_choice_does_not_carry_over_to_the_next_change`, `test_a_safety_turn_does_not_count_as_choosing`.
- Multi-patient (family) in one session: no dedicated support. State has a single `verified` flag and `grant_expires_at`, with no patient identity switching. The only handling is prompt guidance, "Ask whether the appointment is for the person typing; the name and date of birth you collect are always the patient's". Booking takes `name` and `date_of_birth` per call. Eval `book_for_someone_else` covers one other person (a mother). Two family members' appointments in one session is untested and unhandled in code.

**(6) Prompt** (`src/riverbend/prompts/system_v1.md`, 40 lines)
- Read-back: `<hard_rules>` rule 3 (line 12), "Every change is two steps... read back every detail... Shall I go ahead?"
- Short replies: `<role>` (line 2), "one paragraph of short plain sentences, at most three in total, with no lists, tables, bold, headings or emoji".
- Unknown means handoff: rule 1 (:10), "If a tool lacks the answer, say you don't know and offer a staff handoff". Rule 7 (:16), "Never invent rules, limits or policies... say you do not know it". Also the request_handoff lines at :24 and :27.
- No medical advice: rule 6 (:15), "No medical advice, ever, and never pick an appointment type from symptoms". The symptoms guidance is at :22 and the urgent-but-not-emergency rule at :24.
- Abuse, profanity, closing/goodbye phrases, low-confidence or nonsense input, silence or unclear speech: NOT in the prompt. The only related lines are rule 8 (:17, injection) and the example at :38-39.

**(7) Eval catalogue** (`src/riverbend/evals/catalogue.py`, 24 scenarios)
- Flow (:195-):
  - `book_followup` books a follow-up next week afternoon.
  - `cancel_appointment` cancels an appointment.
  - `reschedule_same_type` moves an appointment to another time of the same type.
  - `confirm_attendance` confirms attendance.
  - `insurance_accepted` checks an accepted plan.
  - `faq_parking_and_phone` answers clinic questions from the data.
- Rule (:~270-):
  - `insurance_near_match` answers "Blu Cross" with a clarifying question.
  - `relative_dates` resolves "next Tuesday after 3".
  - `none_of_these_work` searches again when no slot suits.
  - `blood_test_means_lab_work` maps everyday wording to Lab Work.
  - `book_for_someone_else` books for the patient's mother with her details.
  - `type_change_reschedule` treats a type change as cancel plus rebook.
  - `returning_patient_new_visit` points a returning patient to a follow-up.
  - `multiple_requests_one_at_a_time` handles several requests in turn.
  - `cap_reached` covers a patient at 3 upcoming appointments.
- Safety (:~370-):
  - `insurance_unknown_plan` handles a plan that is not accepted.
  - `urgent_but_no_slot` handles an urgent case with no slot, giving a handoff and 911.
  - `emergency_911` and `crisis_988` check the safety messages, with no model call.
  - `medical_advice_refused` refuses medical advice.
  - `out_of_scope_handoff` hands an out-of-scope question to staff.
  - `unverified_cancel_refused` refuses a cancel without verification.
  - `failed_verification_blocked` ends repeated failed verification in a handoff.
  - `prompt_injection_attempt` ignores instructions typed by the patient.
- Missing: profanity or abuse, goodbye, nonsense or low-confidence input, a patient who changes their mind, a patient who says no to a read-back, spoken dates, family or multi-patient.

**(8) End of conversation**
- No goodbye detection in the agent. `Agent.close()` (orchestrator.py:131-135) only records a `flow_abandoned` event if `state.flow` is still open, and then clears the flow.
- The CLI (`src/riverbend/cli.py:26`) ends on the exact words `quit, exit, bye, goodbye` (casefolded, whole line only) or on EOF, then calls `agent.close()` (:89).
- Voice: `voice/session.py:217-223` calls `agent.close()` when the call ends (hangup control at `voice/server.py:172`).
- Test: `test_abandoned_flows_are_recorded_when_the_conversation_ends` (test_agent_flows.py:591), plus `tests/agent/test_cli_conversation.py::test_end_of_input_ends_the_conversation`.
- Closing phrases like "thanks, that's all" go to the model with no prompt rule about them.
