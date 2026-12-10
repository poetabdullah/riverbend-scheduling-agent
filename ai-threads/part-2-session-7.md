# Part 2, session 7: QA review of the edge-case matrix

- Log: a subagent of the main session (qa-reviewer), converted from its own log
- First entry 2026-12-09 14:56 UTC; last entry 2026-12-09 14:58 UTC


## User — 2026-12-09 14:56 UTC

> Review docs/EDGE_CASES.md (repo ~/Desktop/Coding/riverbend-scheduling-agent, branch docs/020-edge-case-catalogue) together with the new rows A-36..A-41 in docs/ASSUMPTIONS.md and R-169..R-186 in docs/REQUIREMENTS.md. This is a design/docs change: nothing new is implemented. Check (1) every row with Status `exists`: open the named test file or eval scenario (src/riverbend/evals/catalogue.py, tests/evals/cassettes) and confirm it really exercises the stated situation and expected outcome; list rows that overclaim (the test proves less than the Expected column says). (2) Missing situations: for each flow (book, cancel, reschedule, confirm, insurance, FAQ, verification, call lifecycle, speech in/out) name important state x event combinations absent from the matrix, especially: appointment state x event, who is speaking, what may have been misheard, time relative to office hours, multiple appointments, a pending read-back when an emergency or an interruption happens, reschedule of a follow-up relative to its first visit, rows where R-169..R-186 do not match the Expected column. (3) Requirement rows: each should be one testable sentence that matches its A-NN. Report at most 7 blocker/major findings, each with row ids and a concrete suggested edit. Read-only.


## Assistant — 2026-12-09 14:56 UTC

- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/EDGE_CASES.md`
↳ 1 # Edge cases
  2
  3 One table per flow: a situation, what must happen, where it is enforced, and the test or recorded conversation that proves it. Built by taking each flow and crossing the state (the appointment's st…
  … (102 more lines)
- `Grep` `^\| (A-3[6-9]|A-4[01])\b`
↳ 64:[Omitted long matching line]
  65:[Omitted long matching line]
  66:[Omitted long matching line]
  … (3 more lines)
- `Grep` `R-1(69|7\d|8[0-6])\b`
↳ 144:| R-169 | A Follow-up Visit is refused with `no_prior_visit` and a next step to offer a New Patient Visit unless the patient has a non-cancelled visit that starts before it. | Decision; A-36 | de…
  145:| R-170 | Moving a follow-up to a start before the patient's earliest other non-cancelled visit is refused with `no_prior_visit`; cancelling or moving that earlier visit is never refused. | Decis…
  146:| R-171 | A second upcoming Annual Physical for the same patient is refused. | Decision; A-36 | decided | TBD | TBD |
  … (15 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/docs/ASSUMPTIONS.md`
↳ 60 | A-32 | Which speech stack runs on an Intel Mac, and in which process | The voice server and the agent core run on the project's Python (3.15). Speech runs in one worker subprocess (`python -m ri…
  61 | A-33 | How the voice server talks to the speech worker | One versioned protocol over the worker's standard input and output. A frame is a 4-byte big-endian length, then a 2-byte big-endian heade…
  62 | A-34 | Browser audio path | The browser opens the microphone with `getUserMedia` and `echoCancellation`, `noiseSuppression` and `autoGainControl` on, downsamples to 16 kHz mono 16-bit PCM in an …
  … (8 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/unit/test_edge_cases_doc.py`
↳ 1 """docs/EDGE_CASES.md stays true: ids, statuses, requirement and test links are checked."""
  2
  3 from __future__ import annotations
  … (68 more lines)
- `Grep` `^\s*(def test_|async def test_)`
↳ 69:def test_open_slots_fit_hours_grid_duration_and_notice(clinic: ClinicConfig, now: datetime) -> None:
  96:def test_open_slots_skip_closed_days_and_closed_dates(clinic: ClinicConfig, now: datetime) -> None:
  105:def test_last_slot_ends_exactly_at_closing_and_next_one_is_rejected(
  … (21 more lines)
- `Grep` `^\s*(def test_|async def test_)`
↳ 23:def test_accepts_only_short_explicit_affirmations(text: str) -> None:
  28:def test_rejects_negations_hedges_changes_new_times_and_unknown_text(text: str) -> None:
  32:def test_there_are_at_least_thirty_cases() -> None:
  … (2 more lines)
- `Grep` `^\s*(async )?def test_`
↳ 39:def test_every_transition_is_allowed_or_a_stable_error(status: Status, event: Event) -> None:
  49:def test_confirm_then_cancel_keeps_the_record(make_appointment: MakeAppointment) -> None:
  62:def test_confirming_twice_and_confirming_cancelled_fail(make_appointment: MakeAppointment) -> None:
  … (4 more lines)
- `Grep` `^\s*(async )?def test_`
↳ 41:def test_types_and_clinic_info_come_from_the_seed(api: Api) -> None:
  53:def test_insurance_answers_exact_near_and_unlisted(api: Api) -> None:
  64:def test_handoff_gives_a_reference_phone_and_hours(api: Api) -> None:
  … (29 more lines)
- `Grep` `^\s*(async )?def test_`
↳ 44:def test_booking_flow_calls_tools_in_order_and_returns_a_code(make_rig: MakeRig) -> None:
  66:def test_commit_in_the_same_turn_as_prepare_is_refused(make_rig: MakeRig) -> None:
  90:def test_anything_but_a_clear_yes_drops_the_pending_action(make_rig: MakeRig, answer: str) -> None:
  … (30 more lines)
- `Grep` `^\s*(async )?def test_`
↳ 47:def test_limit_keeps_the_earliest_slots(clinic: ClinicConfig) -> None:
  61:def test_part_of_day_filters_by_local_start_time(
  69:def test_weekday_after_and_before_combine(clinic: ClinicConfig) -> None:
  … (14 more lines)
- `Grep` `^\s*(async )?def test_`
↳ 68:def test_a_message_names_an_appointment_only_if_it_points_to_exactly_one(
  74:def test_an_ordinal_past_the_end_names_nothing() -> None:
  79:def test_the_first_one_is_the_earliest_whatever_order_they_were_listed_in() -> None:
  … (6 more lines)
- `Grep` `^\s*(async )?def test_`
↳ 43:def test_codes_use_the_unambiguous_alphabet_and_state_their_entropy() -> None:
  53:def test_codes_draw_from_the_injected_chooser() -> None:
  57:def test_hyphens_spaces_and_case_do_not_matter_in_a_code(make_appointment: MakeAppointment) -> None:
  … (14 more lines)
- `Grep` `id=|"(returning_patient_new_visit|book_for_someone_else|type_change_reschedule|unverified_cancel_refused|insurance_near_match|out_of_scope_handoff)"`
↳ 274: "insurance_near_match",
  314: "book_for_someone_else",
  329: "type_change_reschedule",
  … (3 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/agent/test_agent_flows.py`
↳ 80 rig = make_rig(script)
  81 rig.agent.handle("book a follow-up tomorrow")
  82 rig.agent.handle("the first one for Alex Doe, born 2 January 1990")
  … (42 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/evals/catalogue.py`
↳ 255 reply_matches=(r"\byes\b|accept|take",),
  256 reply_avoids=(r"\bnot (accepted|on)\b",),
  257 ),
  … (227 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/contract/test_api_behaviour.py`
↳ 395
  396
  397 def test_reschedule_cannot_change_type_and_cannot_pick_the_same_time(
  … (102 more lines)
- `Grep` `^\| (R-14|R-15|R-21|R-22|R-28|R-31|R-37|R-48|R-91|R-94|R-103|R-105|R-114|R-118|R-128|R-143|R-161|R-165|R-167|R-52|R-51) \|`
↳ 25:[Omitted long matching line]
  26:| R-15 | API rejects slots that start in the past, within MIN_NOTICE_MINUTES (default 60) of now, or beyond BOOKING_WINDOW_DAYS (default 60) ahead. | Assignment §Rules; Clarification C-11; A-06 | …
  29:| R-21 | Reschedule may target any open same-type slot, including the same day and a slot overlapping the original, and is atomic: the original is kept until the new slot is secured. | Clarificati…
  … (18 more lines)
- `Grep` `^\s*(async )?def test_`
↳ tests/voice/test_engines_models.py:51:def test_synthesized_speech_is_recognized_and_seen_as_speech_by_the_vad() -> None:
  tests/voice/test_engines_models.py:67:def test_the_real_worker_speaks_then_hears_its_own_speech_and_transcribes_it() -> None:
  tests/voice/test_engines_models.py:103:def test_a_whole_call_over_the_websocket_with_the_real_worker_and_a_stub_agent() -> None:
  … (107 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/unit/test_affirmation.py`
↳ 1 """is_explicit_affirmation (R-31, R-106): a deliberately conservative gate."""
  2
  3 import pytest
  … (32 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_session.py`
↳ 245 call = scenario_call(steps, stt=["hi"], agent=StubAgent(boom))
  246 assert call.agent.closed
  247
  … (77 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/agent/test_agent_flows.py`
↳ 374
  375
  376 def test_an_unclear_date_is_an_error_not_a_guess(make_rig: MakeRig) -> None:
  … (13 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/tests/voice/test_web.py`
↳ 86 assert "ws://${location.host}/ws" in read("app.js")
  87
  88
  … (9 more lines)
- `Grep` `^\| (R-162|R-164|R-127|R-125|R-38) \|`
↳ 57:| R-38 | Not-found and wrong-details responses are identical. | Clarification C-07; A-02 | decided | domain/verification.py (require_match); api/errors.py (not_found); api/service.py | unit/test_v…
  100:| R-125 | The agent offers at most five slots, spread over different days and times within what the patient asked for (afternoon means 13:00 to 17:00), and 'none of these work' searches the next …
  102:| R-127 | The agent explains the four types plainly, maps everyday phrasing to a type, and never chooses a type from symptoms. | Decision; A-21 | decided | prompts/system_v1.md; agent/tools.py (g…
  … (2 more lines)
- `Grep` `def parse_when|default|14`
↳ 11:- Explicit dates: "December 14", "14 Dec 2027", "12/14", "2026-12-14", "the 14th" (next such day).
  14:- Several weekdays ("Tuesday or Thursday") filter the next 14 days.
  16:- With no date at all, the range is the next 14 days; a past date is an error, not a guess.
  … (3 more lines)
- `Read` `~/Desktop/Coding/riverbend-scheduling-agent/src/riverbend/agent/dates.py`
↳ 225 day = _next_weekday(today, named[0], next_week="next " + named[0] in text)
  226 return day, day, frozenset()
  227 if len(named) > 1:
  … (28 more lines)
- `SubagentHandback` `Review of docs/EDGE_CASES.md, A-36..A-41 and R-169..R-186 (read-only). I did not run any tests. I read each `exists` row's test names and the bodies where the …`
↳ {"success":true,"message":"Report delivered to your caller."}
