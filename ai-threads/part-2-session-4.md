# Part 2, session 4: Map domain and API rules per flow

- Log: a subagent of the main session (Explore), converted from its own log
- First entry 2026-12-09 14:48 UTC; last entry 2026-12-09 14:50 UTC


## User — 2026-12-09 14:48 UTC

> Read-only research in ~/Desktop/Coding/riverbend-scheduling-agent. Goal: a fact sheet of which BUSINESS RULES already exist in the domain and API layers (src/riverbend/domain/, src/riverbend/api/, src/riverbend/storage/) and which tests cover them (tests/unit, tests/property, tests/contract, tests/regression). Also read docs/REQUIREMENTS.md rows (R-nn) and docs/ASSUMPTIONS.md (A-nn) where relevant. For EACH item below answer: exists / partly / absent, the rule as coded, file:line, the R-/A- id, and the test file/name that covers it. Items: (1) Follow-up Visit requires an established patient (prior non-cancelled visit before it) - what exists today; (2) New Patient Visit only for patients without prior visits (suggestion or enforced?); (3) Annual Physical limits; (4) Lab Work preconditions; (5) duplicate booking same patient/type/same day; (6) cancel/reschedule/confirm of a past or already-cancelled appointment, reschedule to the same slot, cancel then rebook same slot; (7) date-of-birth validation (future date, age>120, minors); (8) minimum notice for today's bookings, slots ending exactly at closing, late-hours day, Saturday, closed dates, DST weeks; (9) late cancellation (under 24h) policy (A-31 in the task text may be mis-numbered; find the real decision); (10) per-patient and per-session caps; (11) verification: attempts, lockout rules, session handling, how a 'wrong details' response looks. Also list the appointment types and their rules as modelled (names only; do NOT copy values from data/seed.json into your answer beyond type ids). Report as a compact table (max ~70 lines). Do not edit anything.


## Assistant — 2026-12-09 14:48 UTC

- `Bash` `git status --short | head; find src tests docs -type f -not -name '*.pyc' | grep -v __pycache__ | xargs wc -l | sort -k2 | head -100`
↳ 63 docs/API.md
  125 docs/ARCHITECTURE.md
  63 docs/ASSUMPTIONS.md
  … (97 more lines)
Continuing the read-only research. I'll start with the docs and the domain layer.

- `Bash` `cat -n docs/REQUIREMENTS.md | cut -c1-400; cat -n docs/ASSUMPTIONS.md | cut -c1-500; cat docs/CLARIFICATIONS.md | cut -c1-400`
↳ <persisted-output>
  Output too large (57.2KB). Full output saved to: ~/.claude/projects/-~-Desktop-Coding-riverbend-scheduling-agent/a7a622cd-d2e9-4bdd-926f-da765b7028eb/tool-results/b42agllr7.txt
  
  … (24 more lines)
- `Bash` `cat -n src/riverbend/domain/scheduling.py src/riverbend/domain/limits.py src/riverbend/domain/lifecycle.py src/riverbend/domain/types.py src/riverbend/domain/e…`
↳ 1 """Slot grid, office hours, notice and window, capacity and overlap (R-13 to R-16, R-21, R-103).
  2
  3 `check_slot` is the single rule gate: availability and booking both call it, so they cannot
  … (504 more lines)
- `Bash` `sed -n 19,200p docs/REQUIREMENTS.md | cut -c1-700`
↳ <persisted-output>
  Output too large (36.8KB). Full output saved to: ~/.claude/projects/-~-Desktop-Coding-riverbend-scheduling-agent/a7a622cd-d2e9-4bdd-926f-da765b7028eb/tool-results/bdkzv2e3n.txt
  
  … (11 more lines)
- `Bash` `cat -n docs/ASSUMPTIONS.md | cut -c1-900; cat docs/CLARIFICATIONS.md | cut -c1-500`
↳ <persisted-output>
  Output too large (31KB). Full output saved to: ~/.claude/projects/-~-Desktop-Coding-riverbend-scheduling-agent/a7a622cd-d2e9-4bdd-926f-da765b7028eb/tool-results/biq3u8bib.txt
  
  … (12 more lines)
- `Bash` `grep -n -i -E "follow|new patient|annual|lab|duplicate|same day|birth|dob|minor|24 ?h|late cancel|saturday|dst|closing|past|already|cap|attempt|lock|session|wr…`
↳ 23:| R-12 | Agent offers only slots returned by the availability API. | Assignment §Rules | stated | agent/tools.py (slot handles from find_slots) | agent/test_agent_flows.py |
  24:| R-13 | Availability returns only open slots of the requested type inside the range, on the 15-minute grid anchored to each day's opening, each fitting the type's duration, with no buffer between…
  25:| R-14 | API rejects a booking when any instant of the requested interval is already at SLOT_CAPACITY (default 1) active appointments, whatever their types or durations, using one shared function …
  … (43 more lines)
- `Bash` `sed -n 28,31p docs/REQUIREMENTS.md | cut -c1-900; sed -n 60,70p docs/REQUIREMENTS.md | cut -c1-500; cat -n src/riverbend/domain/config.py src/riverbend/domain/…`
↳ | R-18 | API rejects a reschedule that changes the appointment type, and the agent tells the patient this means cancel plus a new booking. | Assignment §Rules | stated | api/service.py; domain/lifecy…
  | R-21 | Reschedule may target any open same-type slot, including the same day and a slot overlapping the original, and is atomic: the original is kept until the new slot is secured. | Clarification …
  | R-22 | When a patient has several upcoming appointments, the agent asks which one; the code refuses to prepare a cancel, reschedule or confirm unless the patient's own words, since the appointments…
  … (294 more lines)
- `Bash` `grep -n -E "^\| A-(0[1-9]|[1-3][0-9]) " docs/ASSUMPTIONS.md | cut -c1-700`
↳ 9:| A-01 | What a confirmation code or name plus date of birth proves | A code unlocks only its own appointment. Name plus date of birth matches after trimming and case-folding the name, with an exac…
  10:| A-02 | Attempt limits, enumeration and unauthenticated reads | Failed verifications are counted per session (the CLI session id, sent as a header); 3 cumulative failures make the API refuse furt…
  11:| A-03 | Confirmation code format | 8 characters from 32 symbols (`0-9` and `A-Z` without `I`, `L`, `O` and `U`) drawn from a CSPRNG: 40 bits of entropy. Shown as two groups of four (SGPM-HB10); l…
  … (32 more lines)
Now the API service, schemas and app.

- `Bash` `cat -n src/riverbend/api/service.py | sed -n 1,504p`
↳ 1 """Application service: every route calls one method here; all rules come from the domain layer.
  2
  3 Writes happen inside one write transaction, so the capacity check and the insert are atomic (R-14,
  … (501 more lines)
- `Bash` `cat -n src/riverbend/api/schemas.py src/riverbend/api/errors.py; grep -n -i -E "birth|dob|date_of_birth" src/riverbend/api/*.py src/riverbend/domain/*.py src/r…`
↳ 1 """Request and response models. Times are ISO-8601 with offset in the hospital zone (R-103)."""
  2
  3 from __future__ import annotations
  … (234 more lines)
- `Bash` `grep -rn -i -E "follow-up|follow_up|new-patient|annual|lab-work|established|returning|prior visit" src --include=*.py --include=*.md | grep -v "evals/catalogue…`
↳ src/riverbend/storage/models.py:35: """One row per normalised name plus date of birth, so a returning patient links up (A-17)."""
  src/riverbend/prompts/system_v1.md:12:3. Every change is two steps. Call a prepare tool, read back every detail in its read_back: the type, the weekday, day, month, time and zone, and for a booking t…
  src/riverbend/prompts/system_v1.md:22:Explain the four appointment types plainly when asked (use get_clinic_info with appointment_types) and map everyday words: a blood test is Lab Work, a first visi…
  … (29 more lines)
- `Bash` `ls tests tests/unit tests/property tests/contract tests/regression; python3 -c " import json;d=json.load(open('data/seed.json'));print([ (f['question']) for f …`
↳ tests:
  __pycache__
  agent
  … (67 more lines)
- `Bash` `grep -n -i "notice_policy" -r src | cut -c1-240; grep -n -E "def test_" tests/unit/test_scheduling.py tests/unit/test_lifecycle.py tests/unit/test_narrowing_li…`
↳ src/riverbend/agent/tools.py:494: policy = self._notice_policy()
  src/riverbend/agent/tools.py:496: out["notice_policy"] = policy
  src/riverbend/agent/tools.py:499: def _notice_policy(self) -> str | None:
  … (65 more lines)
- `Bash` `grep -n -E "def test_|^class " tests/contract/test_api_behaviour.py tests/contract/test_api_rules.py tests/property/test_domain_invariants.py tests/regression/…`
↳ tests/regression/test_011_parallel_app_startup.py:31:def test_many_apps_can_start_at_the_same_time() -> None:
  tests/regression/test_015_prepare_does_not_use_up_the_code_source.py:27:def test_a_prepare_leaves_the_recorded_code_for_the_real_booking() -> None:
  tests/contract/test_grant_and_sessions.py:28:def test_the_verification_deadline_has_the_clinic_zones_offset_not_utc(api: Api) -> None:
  … (53 more lines)
- `Bash` `sed -n 200,218p tests/contract/test_api_behaviour.py; sed -n 436,500p tests/contract/test_api_behaviour.py; sed -n 190,260p tests/contract/test_api_rules.py; s…`
↳ def test_slot_rule_violations_are_422_with_stable_codes(api: Api, start: str, code: str) -> None:
  error(api.book(S1, start, api.clinic.types[0].id), 422, code)
  
  … (211 more lines)
- `Bash` `python3 -c " import json;d=json.load(open('data/seed.json'));print({k:(v if v is None else 'open') for k,v in d['officeHours'].items() if k not in('notes','clo…`
↳ {'monday': 'open', 'tuesday': 'open', 'wednesday': 'open', 'thursday': 'open', 'friday': 'open', 'saturday': 'open', 'sunday': None}
  2
  tests/unit/test_scheduling.py:262: late = make_appointment(nine + timedelta(minutes=15), name="B Two")
  … (22 more lines)
- `Bash` `python3 -c " import json;d=json.load(open('data/seed.json'))['officeHours'] from collections import Counter print(Counter((v['open'],v['close']) if v else None…`
↳ 4
  ['thursday', 'saturday']
  
  … (61 more lines)
Read-only pass done. All paths are under `~/Desktop/Coding/riverbend-scheduling-agent`. Appointment type ids are `new-patient`, `follow-up`, `annual-physical` and `lab-work`. Each has only `id`, `name` and `duration_minutes` (`domain/types.py:22`, R-07). There are no per-type rules anywhere in the domain, API or storage. `check_slot` takes `type_id` only to look up the duration.

| # | Item | Status | Rule as coded (file:line) | R-/A- | Test coverage |
|---|---|---|---|---|---|
| 1 | Follow-up needs an established patient | **Absent** | `api/service.py:369-402` (`_book`) never reads the type, and no code path checks prior visits. Cancelled rows are kept (`domain/lifecycle.py:41`), so the data to check exists. | None. No R- row or A- entry says it is required. | None. Tests book `follow-up` freely for new patients (`tests/agent/test_agent_guarantees.py:34`). |
| 2 | New Patient only for patients without prior visits | **Partly, prompt-only** | Not enforced in code. `prompts/system_v1.md:23` tells the model to say a Follow-up may fit and then respect the patient's choice. The agent is never blocked. | R-128 (decided), A-21 | `evals/test_evals.py` recorded scenario `returning_patient_new_visit`. Nothing in unit, contract or property. |
| 3 | Annual Physical limits | **Absent** | Only the duration applies, through `slot_for` (`domain/scheduling.py:30`). No frequency, age or gap limit. | R-07 covers only the type's existence and duration. | `unit/test_knowledge_and_config.py` (R-07 only) |
| 4 | Lab Work preconditions | **Absent** | No fasting, referral or order check. Only prompt wording: "blood test is Lab Work" (`system_v1.md:22`). | R-127 (mapping only; never picks a type from symptoms) | Eval `blood_test_means_lab_work` |
| 5 | Duplicate booking, same patient, type and day | **Absent**. Overlap is covered. | `scheduling.py:111-115` rejects only an active appointment of the same patient (`patient.key`) that overlaps in time. Back-to-back and a second same-type booking later the same day are allowed. The per-patient cap of 3 upcoming (see 10) is the only brake. | R-14, A-06 | `unit/test_scheduling.py:268` (overlap gives the same error as a full slot; back-to-back allowed). `contract/test_api_behaviour.py:175`. No test for same type and same day at different times. |
| 6a | Cancel, reschedule or confirm a past appointment | **Exists** | `lifecycle.ensure_not_started` (`lifecycle.py:54-57`) raises `appointment_in_past` (409) when `slot.start <= now`. It is called in `_reschedule` (`service.py:414`) and `_simple` (`:451`). | R-118, A-18 | `unit/test_lifecycle.py:102`. `contract/test_api_rules.py:170` (a minute earlier is allowed). `test_api_behaviour.py:464`. |
| 6b | Cancel, reschedule or confirm an already-cancelled appointment | **Exists** | `_TRANSITIONS` (`lifecycle.py:18-25`) has nothing out of CANCELLED, so it raises `invalid_transition` (409). Confirming twice also fails. A cancelled appointment cannot be found by code or by identity, because `match_code` and `match_identity` keep only active ones (`verification.py:55,63`). | R-91, A-05 | `unit/test_lifecycle.py:62,94`. `contract/test_api_behaviour.py:438-462` covers the 409s and the 404 on code lookup. |
| 6c | Reschedule to the same slot | **Exists** | `service.py:416-418`: `wanted == current.slot` raises `same_time` (409, `api/errors.py:60`). The comparison is on the whole slot, so a start with the same time but a different length cannot happen. | R-21. Row text allows "same day and overlapping", but A-05 is not explicit about same time. | `test_api_behaviour.py:397` (`..._cannot_pick_the_same_time`). `:415` covers overlap with its own original. |
| 6d | Cancel, then rebook the same slot | **Exists** | `at_capacity` counts only `a.active` (`scheduling.py:47`), so a cancelled slot is free at once. Cancelled bookings still count toward the session cap (`limits.py:23`). | R-94, A-05, A-15 | `unit/test_scheduling.py:237`. `contract/test_api_behaviour.py:438` shows the slot is offered again, but there is no explicit rebook-and-commit test. |
| 7 | Date-of-birth validation | **Partly** | `service.py:68,372-373`: `1900-01-01 <= dob <= today` (clinic zone) or `invalid_request` (422). A dob of today is accepted. There is no age > 120 rule, only the 1900 floor, so the oldest accepted age is more than 120. There is no minor rule and no guardian handling. The format must be a valid `date` (`schemas.py:84`). Lookup accepts any date, since a wrong dob must look like not-found. | No R- or A- row for DOB plausibility. R-120 (DOB never returned) and R-146 (read-back) are adjacent. | `contract/test_api_behaviour.py:204-212` (2999 and 1800 are refused). Nothing for the boundaries or minors. |
| 8a | Minimum notice, today's bookings | **Exists** | `scheduling.py:79-82`: past gives `slot_in_past`; under `min_notice_minutes` (default 60) gives `insufficient_notice`. Exactly 60 minutes is accepted. | R-15, A-06 | `unit/test_scheduling.py:193`. `contract/test_api_rules.py:197`. `property/test_domain_invariants.py:38`. |
| 8b | Slot ending exactly at closing | **Exists** | `scheduling.py:69` rejects only `local_end.time() > hours.close`, so ending at closing is allowed. A start or end on the next local day gives `outside_office_hours` (`:67`). | R-16, A-06 | `unit/test_scheduling.py:105,118`. `contract/test_api_rules.py:197`. |
| 8c | Late-hours day and Saturday | **Exists via the seed** | `hours_on` reads `weekly_hours[weekday]` (`config.py:48-52`). The seed gives Thursday and Saturday a different close from Monday, and Sunday is closed. There is no special-casing in code. | R-16, A-06, Seed:officeHours | The per-day rule is exercised by `unit/test_scheduling.py:96,139` and the property test, which loops over all days. I found no test that names Saturday or the late day. |
| 8d | Closed dates | **Exists** | `scheduling.py:64-65` raises `closed_date`. `hours_on` also returns None. The seed has 2 closed dates. | R-16 | `unit/test_scheduling.py:96,150`. `test_api_behaviour.py:200` (stable code). |
| 8e | DST weeks | **Exists** | Slots are stored in UTC, so duration is real elapsed time (`types.py:35`, `scheduling.py:34`). The grid is anchored to local opening. | R-103, A-07 | `unit/test_scheduling.py:332,340,362` (spring forward and fall back). `contract/test_api_rules.py:241` (offsets). |
| 9 | Late cancellation under 24h | **Decided: not enforced** | There is no 24h logic in the domain or API. The real decision is **A-09 / R-105** (not A-31, which is mutation testing). The agent adds the seed FAQ cancellation answer as `notice_policy` to the read-back for cancel and reschedule, and never blocks (`agent/tools.py:493-503`). The text is found by matching the word "cancel" in the FAQ question. A-09 rejects "Blocking late cancellations". | R-105, A-09 | `tests/agent/test_agent_flows.py` (R-105 tool test). I did not read its exact test name. |
| 10a | Per-patient cap | **Exists** | `limits.py:13-19`: active appointments with `start > now` must be below `max_upcoming_per_patient` (default 3), or `too_many_upcoming_appointments` (409). It is checked by name plus dob key. The message tells the patient to cancel or reschedule one, or ask for staff (`api/errors.py:85-92`). | R-114, R-122, A-15, A-19 | `unit/test_narrowing_limits_display.py:108`. `contract/test_api_behaviour.py:480` (the cap is per patient). `contract/test_storage.py:207` (concurrent writers). |
| 10b | Per-session cap | **Exists** | `limits.py:22-25`: `max_bookings_per_session` (default 2), cancelled bookings included. It returns 429 `session_booking_limit`, with the handoff next step. The count comes from `uow.count_session_bookings`. | R-114, A-15 | `unit/test_narrowing_limits_display.py:122`. `contract/test_api_behaviour.py:493`. |
| 11a | Verification attempts and lockout | **Exists** | `AttemptTracker` (`verification.py:125-168`): 3 cumulative failures per session (`session_attempt_limit`), and a success never resets the count. The attempt is reserved before it runs (`begin_attempt`) so parallel guesses cannot slip past. Once blocked, the API returns `session_blocked` (429) with the handoff next step. No record is ever locked. | R-37, A-02 | `unit/test_verification.py:115,129,139`. `contract/test_api_behaviour.py:271,291`. |
| 11b | Global throttle | **Exists** | More than 10 failures a minute across all sessions adds a progressive delay (1 s per excess failure, capped at 30 s), never a refusal. A session with a verified grant is exempt. The delay is awaited without holding a thread (`service.py:175-190`). | R-107, A-02, A-28 | `unit/test_verification.py:156,173`. `contract/test_api_behaviour.py:307`. `contract/test_verification_delay_is_not_blocking.py`. |
| 11c | Session handling | **Exists** | The session id is the `X-Session-Id` header (8-100 characters of `[A-Za-z0-9_-]`, `schemas.py:10`). A missing header gives 422. A successful lookup issues a grant listing the unlocked appointment ids. The grant lasts 15 minutes (`grant_ttl_minutes`) and a later verification extends it. A booking grants access to the new appointment but is not a verified grant (`verification.py:90-105`). Without a grant the API returns the same 404 (`_require_grant`, `service.py:323`). Logs carry only a fingerprint of the session id. | R-108, R-157, A-02, A-27 | `unit/test_verification.py:186,202,214,238`. `contract/test_api_behaviour.py:360`. `contract/test_grant_and_sessions.py`. |
| 11d | "Wrong details" response | **Exists** | Not-found, wrong details and a missing grant all return HTTP 404 with the same body: `{code:"not_found", message:"No matching appointment was found.", next_step:"Ask the patient to check their details or confirmation code, or offer a handoff."}` (`api/errors.py:37-44`). A name or dob mismatch is not distinguishable from "no such patient". The domain raises `VerificationFailedError` ("We could not verify those details."), which the service maps to `not_found()`. | R-36, R-38, A-01 | `unit/test_verification.py:92`. `contract/test_api_behaviour.py:243` (byte-identical). |

**Where the rules live.**
- Slot gate: `domain/scheduling.py::check_slot`, used by both booking and availability, with `clinic_fit_error` for hours, closed dates and grid.
- Caps: `domain/limits.py`.
- State machine: `domain/lifecycle.py`.
- Verification: `domain/verification.py`.
- Error mapping: `api/errors.py`.
- The only DOB check and the cap and booking order: `_book` in `api/service.py:369-402`. It checks DOB, then type, then the session cap, then the patient cap, then the slot.
- Storage (`storage/sql.py`, `models.py`) holds data only. It has no business rules beyond the unique key on patient name plus dob (`models.py:38`) and one write transaction per change (R-111).

**Related tests.**
- `tests/property/test_domain_invariants.py` checks every open slot against the hours, grid and notice rules, and that availability and booking agree.
- `tests/regression/` holds only the date-parsing, startup and code-source regressions. Nothing there covers the items above.

**Gaps against your list.**
- Items 1, 3, 4 and 5 (same type, same day) have no rule at all.
- Item 2 is prompt-only, backed by one recorded eval scenario.
- DOB has no age or minor logic beyond the 1900 floor.
- Late cancellation was deliberately left unenforced by A-09, so adding a rule would reverse that decision.
