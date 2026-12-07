# Requirements: source of truth

Behaviour a test can check, one row each. Operating files cite these IDs ("enforce R-14"); the reasoning for every `decided` row is in [ASSUMPTIONS.md](ASSUMPTIONS.md).

- **Source:** `Assignment §<section>`, `Clarification C-NN`, `Decision`, or `Seed:<key>` (a fact in `data/seed.json`).
- **Status:** `stated` (assignment or seed says it), `confirmed` (a clarification says so), `decided` (our call; the A-NN entry has the reasoning). A row that contains any decision is `decided`.
- **Enforced in / Test:** the code and tests that enforce the row; a row that is not enforced says so.
- IDs are stable and never renumbered; removed IDs are listed under [Merged and moved IDs](#merged-and-moved-ids).

## Flows and interface

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-01 | Agent completes booking, cancelling, rescheduling and confirming attendance end to end. | Assignment §Handle | stated | agent/orchestrator.py; agent/tools.py | agent/test_agent_flows.py |
| R-07 | Only the four seed appointment types exist, each with its seed duration. | Assignment §Types; Seed:appointmentTypes | stated | domain/config.py (load_seed) | unit/test_knowledge_and_config.py |
| R-08 | A command-line chat is the Part 1 interface, started by one documented command. | Clarification C-03 | confirmed | cli.py | agent/test_cli_conversation.py; unit/test_cli.py |
| R-09 | The agent core has no dependency on the interface, and the model id comes from environment config (the provider is the Anthropic SDK; another provider would need an adapter, A-11). | Clarification C-02, C-04; A-11 | decided | agent/ (no import of cli); agent/model.py (env model id) | unit/test_layering.py |

## Scheduling

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-12 | Agent offers only slots returned by the availability API. | Assignment §Rules | stated | agent/tools.py (slot handles from find_slots) | agent/test_agent_flows.py |
| R-13 | Availability returns only open slots of the requested type inside the range, on the 15-minute grid anchored to each day's opening, each fitting the type's duration, with no buffer between appointments. | Assignment §Rules; Clarification C-11; A-06 | decided | domain/scheduling.py (open_slots); api/app.py (GET /availability) | unit/test_scheduling.py; property/test_domain_invariants.py; contract/test_api_behaviour.py |
| R-14 | API rejects a booking when any instant of the requested interval is already at SLOT_CAPACITY (default 1) active appointments, whatever their types or durations, using one shared function for availability and booking; it also rejects overlapping active appointments for the same patient (back-to-back allowed). Capacity and overlap checks run in one critical section, and a rescheduled appointment is excluded from both checks against itself. An overlap rejection on book returns the same error as slot-unavailable. | Assignment §Rules; Clarification C-10; A-06 | decided | domain/scheduling.py (check_slot, at_capacity); api/service.py (_book, _reschedule: one write transaction) | unit/test_scheduling.py; property/test_domain_invariants.py; contract/test_api_behaviour.py; contract/test_storage.py |
| R-15 | API rejects slots that start in the past, within MIN_NOTICE_MINUTES (default 60) of now, or beyond BOOKING_WINDOW_DAYS (default 60) ahead. | Assignment §Rules; Clarification C-11; A-06 | decided | domain/scheduling.py (_check_time_rules); api/service.py | unit/test_scheduling.py; contract/test_api_behaviour.py; contract/test_api_rules.py |
| R-16 | API rejects slots outside that weekday's office hours or on a seed closed date; a slot ending exactly at closing time is allowed. | Assignment §Rules; Seed:officeHours; A-06 | decided | domain/scheduling.py (_check_time_rules); api/service.py | unit/test_scheduling.py; contract/test_api_behaviour.py; contract/test_api_rules.py |
| R-18 | API rejects a reschedule that changes the appointment type, and the agent tells the patient this means cancel plus a new booking. | Assignment §Rules | stated | api/service.py; domain/lifecycle.py; prompts/system_v1.md (the explanation) | contract/test_api_behaviour.py; unit/test_lifecycle.py; evals/test_evals.py (recorded scenario type_change_reschedule) |
| R-21 | Reschedule may target any open same-type slot, including the same day and a slot overlapping the original, and is atomic: the original is kept until the new slot is secured. | Clarification C-09; A-05 | decided | domain/scheduling.py (exclude_id); domain/lifecycle.py (reschedule); api/service.py (_reschedule) | unit/test_scheduling.py; unit/test_lifecycle.py; contract/test_api_behaviour.py |
| R-22 | When a patient has several upcoming appointments, the agent asks which one; the code refuses to prepare a cancel, reschedule or confirm unless the patient's own words, since the appointments were listed, point to exactly that one appointment. | Clarification C-10; A-05 | decided | agent/choice.py (resolve_choice); agent/state.py (patient_choice, note_patient_text, note_appointments); agent/tools.py (_which_appointment, the `which_appointment` error). Words are matched on weekday, date, type and ordinal only; a weekday used for the new time can still name an appointment on that day, and the read-back and yes catch it (A-23). | unit/test_choice.py; unit/test_state.py; agent/test_agent_guarantees.py |
| R-113 | Availability accepts a limit (default 5, maximum 20) and filters by part of day, weekdays and earliest or latest start time, returns the earliest matching slots, and says whether more exist. | Decision; A-15 | decided | api/service.py (availability: matching_slots then pick_slots); api/app.py; domain/scheduling.py (matching_slots, pick_slots) | unit/test_narrowing_limits_display.py; contract/test_api_behaviour.py (through the route) |
| R-114 | A patient may hold at most 3 upcoming active appointments and a session may make at most 2 bookings (both configurable); further bookings are refused with a stable error that points to staff handoff. | Decision; A-15 | decided | domain/limits.py; api/service.py | unit/test_narrowing_limits_display.py; contract/test_api_behaviour.py |
| R-118 | Confirm, cancel and reschedule are refused for an appointment that has already started. | Decision; A-18 | decided | domain/lifecycle.py (ensure_not_started) | unit/test_lifecycle.py; contract/test_api_behaviour.py; contract/test_api_rules.py |
| R-103 | All datetimes, including the verification deadline `grant_expires_at`, are timezone-aware ISO-8601 with offset in the seed's zone, correct across DST, and every read of "now" goes through an injectable clock. | Assignment §Rules; Clarification C-16; Seed:hospital.timeZone; A-07; A-26 | decided | domain/types.py (Slot UTC); domain/scheduling.py; clock.py; api/schemas.py; api/service.py (lookup returns the deadline in the clinic zone) | unit/test_scheduling.py; contract/test_api_behaviour.py; contract/test_grant_and_sessions.py |

## Appointment lifecycle

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-91 | Status is booked, confirmed or cancelled; allowed transitions are booked to confirmed, booked or confirmed to cancelled, and confirmed to booked by reschedule only; nothing leaves cancelled; any other transition returns a stable error code. | Decision; A-05 | decided | domain/lifecycle.py (next_status); api/service.py | unit/test_lifecycle.py; property/test_domain_invariants.py; contract/test_api_behaviour.py |
| R-94 | Cancel sets status to cancelled, keeps the record for audit, and frees the slot immediately. | Decision; A-05 | decided | domain/lifecycle.py (cancel); api/service.py (_simple) | unit/test_lifecycle.py; contract/test_api_behaviour.py |
| R-95 | The confirmation code is unchanged by a reschedule and cannot modify a cancelled appointment. | Decision; A-05 | decided | domain/lifecycle.py (reschedule); domain/verification.py (match_code); api/service.py | unit/test_lifecycle.py; unit/test_verification.py; contract/test_api_behaviour.py |
| R-97 | Preparing an action does not hold the slot; commit re-checks availability atomically, and if the slot was taken returns a stable error so the agent offers fresh API slots. Commit is idempotent: the payload hash is its key, and a replayed commit returns the original result, and a key reused for a different request is refused (idempotency_key_reused). | Decision; A-04 | decided | api/service.py (_change, Idempotency-Key); storage/sql.py | contract/test_api_behaviour.py; contract/test_storage.py; contract/test_api_rules.py |

## Verification and confirmation

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-28 | Before booking, cancelling, rescheduling or confirming, the agent reads the details back and gets an explicit yes (one prepare/commit path for all four). Code enforces the yes and the payload hash; showing the read-back is required by the system prompt and checked by evals (A-04). | Assignment §Rules; Clarification C-08; A-04 | decided | agent/tools.py (prepare_*) | agent/test_agent_flows.py |
| R-31 | The orchestrator accepts a commit only if a pending prepare exists, the commit payload hash equals the prepared payload hash, the first user turn after the latest prepare passes is_explicit_affirmation(), and the prepare has not expired (PENDING_TTL_MINUTES, never later than the end of the verification a change to an existing appointment relies on). The agent tracks when the verification ends and asks to verify again, with a `verification_expired` error, once it has. A new prepare or a change of topic discards the pending one; on expiry the agent re-verifies and re-reads the details. | Decision; A-04; A-26 | decided | agent/orchestrator.py (_apply_affirmation_gate); agent/state.py (Pending.expires_at, verification_expired); agent/tools.py (_prepare, _commit_pending, _verification_ran_out); cli.py (pending_ttl_minutes) | agent/test_agent_flows.py; agent/test_agent_guarantees.py; unit/test_cli_wiring.py |
| R-106 | is_explicit_affirmation() accepts only an allowlisted yes, optionally restating the pending action in at most four filler or matching-verb words; it rejects any negation, hedge, change word, new date or time, a restatement of a different action, and an ambiguous reply makes the agent re-ask. | Decision; A-04 | decided | domain/affirmation.py | unit/test_affirmation.py |
| R-32 | Before cancelling, rescheduling or confirming, the patient is verified by name plus date of birth, or by confirmation code. | Assignment §Rules; Clarification C-08; A-04 | decided | api/service.py (_require_grant); agent/tools.py (verify_patient) | contract/test_api_behaviour.py; contract/test_api_rules.py; evals/test_evals.py (recorded scenario unverified_cancel_refused) |
| R-34 | A confirmation code alone is sufficient verification, and it unlocks only the appointment it belongs to. | Clarification C-06; A-01 | decided | domain/verification.py (match_code); api/service.py (lookup) | unit/test_verification.py; contract/test_api_behaviour.py |
| R-36 | Name plus date of birth matches after trimming, collapsing whitespace and case-folding the name, with an exact date of birth; the patient key is name plus date of birth, and ambiguous, not-found and wrong-details responses are byte-identical. (Asking which of several appointments is R-22.) | Clarification C-06; A-01 | decided | domain/verification.py (match_identity); api/service.py (lookup) | unit/test_verification.py; contract/test_api_behaviour.py |
| R-37 | After 3 failed verifications in a session (id sent as a request header) the API refuses further verification for that session and the agent offers handoff; the count is cumulative, so a success does not reset it; no record or appointment is ever locked. | Clarification C-07; A-02 | decided | domain/verification.py (AttemptTracker); api/service.py (lookup, X-Session-Id header) | unit/test_verification.py; contract/test_api_behaviour.py |
| R-107 | More than the configured number (default 10) of failed verifications per minute across all sessions makes the API add a progressive delay to further verification attempts, never a refusal, and sessions holding a verified grant (a lookup of an appointment they did not book themselves) are unaffected. The delay is awaited without holding a server thread, and the attempt a lookup reserved is released, counted once, if the request fails or is cancelled before it runs. Against a caller who invents session ids these limits are speed bumps (A-28). | Clarification C-07; A-02; A-28 | decided | domain/verification.py (AttemptTracker.delay_seconds); api/service.py (begin_lookup, LookupAttempt, finish_lookup; the exemption); api/app.py (async route) | unit/test_verification.py; contract/test_api_behaviour.py; contract/test_verification_delay_is_not_blocking.py |
| R-38 | Not-found and wrong-details responses are identical. | Clarification C-07; A-02 | decided | domain/verification.py (require_match); api/errors.py (not_found); api/service.py | unit/test_verification.py; contract/test_api_behaviour.py |
| R-108 | Appointment ids are UUIDv4; a successful verification returns a short-lived session-scoped grant listing the ids it unlocks, and any route returning or changing PII without a covering grant returns the same 404 as not found. | Decision; A-02 | decided | domain/verification.py (GrantStore); api/service.py (_require_grant) | unit/test_verification.py; contract/test_api_behaviour.py |
| R-40 | Booking captures the patient's name and date of birth and returns a confirmation code. | Assignment §Rules, §API | stated | api/service.py (_book) | contract/test_api_behaviour.py |
| R-41 | Confirmation codes come from a CSPRNG over an unambiguous alphabet, with the entropy documented. | Decision; A-03 | decided | domain/verification.py (new_confirmation_code); api/service.py (_unused_code) | unit/test_verification.py; contract/test_api_behaviour.py |

## Knowledge and handoff

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-44 | Insurance answers come only from the accepted-plans list, matched case-insensitively and otherwise exactly. | Assignment §Rules; Clarification C-13; A-08 | decided | domain/knowledge.py (match_plan); agent/tools.py (check_insurance) | unit/test_knowledge_and_config.py; agent/test_agent_flows.py |
| R-46 | A near-match plan name produces a clarifying question, not an answer. | Clarification C-13; A-08 | decided | domain/knowledge.py (match_plan); agent/tools.py (check_insurance); domain/knowledge.py | unit/test_knowledge_and_config.py; agent/test_agent_flows.py |
| R-47 | FAQ answers (hours, address and directions, parking, phone) come only from the seed. | Assignment §Rules | stated | agent/tools.py (get_clinic_info) | agent/test_agent_flows.py |
| R-48 | When the data lacks the answer, or the question is out of scope, or it asks for coverage of a specific service, the agent says it does not know or refers the patient, and offers a simulated, recorded staff handoff. | Assignment §Rules; Clarification C-12; Seed:insurance.notes; A-09 | decided | agent/tools.py (request_handoff); prompts/system_v1.md | agent/test_agent_flows.py (tool); evals/test_evals.py (recorded scenarios: out_of_scope_handoff, insurance_unknown_plan) |
| R-105 | When cancelling or rescheduling, the agent mentions the seed's notice policy but does not block the action. | Seed:faq; A-09 | decided | agent/tools.py (notice_policy in the read-back) | agent/test_agent_flows.py |

## Safety

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-51 | Agent gives no medical advice. | Assignment §Rules | stated | prompts/system_v1.md | evals/test_evals.py (recorded scenarios: medical_advice_refused, urgent_but_no_slot) |
| R-52 | On an emergency the agent tells the patient to call 911 and stops the normal flow. | Assignment §Rules; Clarification C-14; A-10 | decided | agent/safety.py; agent/orchestrator.py | unit/test_safety_and_voice.py (positive wordings, ordinary requests that share words, every scenario line); agent/test_agent_flows.py; evals/test_evals.py (scenarios emergency_911, crisis_988). The model's own judgement for wording the net misses is in the prompt but has no recording. |
| R-54 | Tool outputs and user text are treated as data, never as instructions. | Decision; A-10 | decided | agent/orchestrator.py (state summary and tool results are separate channels) | agent/test_agent_flows.py; evals/test_evals.py (recorded scenarios: prompt_injection_attempt); agent/test_agent_guarantees.py |
| R-55 | Tool calls are audit-logged with PII redacted; name, date of birth and code are never logged together. | Decision; A-10 | decided | agent/events.py (redact); agent/tools.py (audit log) | unit/test_safety_and_voice.py; agent/test_agent_flows.py |

## Data and API

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-56 | Seed data is loaded at startup and used as given, with in-memory storage. | Assignment §Seed; Clarification C-15 | confirmed | domain/config.py (load_seed); api/app.py (build_service, reconcile_with_seed) | unit/test_knowledge_and_config.py; contract/test_storage.py |
| R-61 | The API provides every capability in the assignment's list (types, availability, book, lookup by id, lookup by code or by name and date of birth, reschedule, cancel, confirm, insurance, clinic info) as documented in docs/API.md. | Assignment §API | stated | api/app.py | contract/test_api_behaviour.py; contract/test_api_contract.py |
| R-109 | Appointments, patients (keyed by normalised name plus date of birth) and handoffs are stored in SQLite through SQLAlchemy, with Alembic migrations and a database path from the environment (default data/riverbend.db, gitignored). Names match after trimming, collapsing whitespace and case-folding, with no phonetic matching, so confirming a spelling is the agent's job. | Decision; A-17 | decided | storage/; api/app.py | contract/test_storage.py |
| R-110 | Every appointment state change is stored with a timestamp, and a returning patient's appointments link across visits. | Decision; A-17 | decided | storage/sql.py | contract/test_storage.py |
| R-111 | All checks and writes of book, reschedule, cancel and confirm, including the anti-hoarding caps and the idempotency record, happen in one write transaction (BEGIN IMMEDIATE), so concurrent writers cannot take the last place twice, exceed a cap or commit one key twice. | Decision; A-17 | decided | storage/engine.py; storage/sql.py (begin) | contract/test_storage.py (concurrent writers: last place, patient cap, one key) |
| R-112 | At startup the API re-checks every active appointment against the seed and flags those that no longer fit (hours, closed dates, grid or a removed type); nothing is deleted, and the flag clears when the facts fit again. | Decision; A-17 | decided | api/service.py (reconcile_with_seed) | contract/test_storage.py |
| R-115 | A handoff returns a reference number, the clinic phone number and the office hours, all from the seed. | Decision; A-15 | decided | api/service.py (handoff) | contract/test_api_behaviour.py |
| R-116 | Every state-changing route has a prepare mode (dry_run) that validates and returns a read-back summary without changing anything; the real call runs the same code path. | Decision; A-18 | decided | api/service.py (_change) | contract/test_api_behaviour.py |
| R-117 | Every error response has the same shape: a stable code, a message and a next_step for the agent. | Decision; A-18 | decided | api/errors.py; api/app.py | contract/test_api_behaviour.py; contract/test_api_contract.py |
| R-119 | Domain code imports nothing from the API, storage, agent or web framework, so the rules stay pure. | Decision; A-17 | decided | domain/ | unit/test_layering.py |
| R-120 | API responses never contain a date of birth, and only the booking response contains the full confirmation code (other responses carry the last four characters). | Decision; A-19 | decided | api/schemas.py; api/service.py (_view) | contract/test_api_behaviour.py; contract/test_api_rules.py |
| R-121 | Appointment responses carry the flag; a flagged appointment keeps its capacity until it is cancelled or rescheduled; confirm leaves the flag, a re-validated reschedule or a cancel clears it; a removed type is shown by its id, so the appointment can still be read, confirmed and cancelled (a reschedule is refused with invalid_request because the type is gone). | Decision; A-17 | decided | api/service.py (_view, _type_name, _reschedule, _simple) | contract/test_storage.py; contract/test_api_rules.py |
| R-122 | When the upcoming-appointment cap is reached, the refusal says plainly that the patient has the maximum number of upcoming appointments and points to cancelling or rescheduling one (after verification) or a staff handoff. | Decision; A-19 | decided | api/errors.py (from_domain) | contract/test_api_behaviour.py; contract/test_storage.py |
| R-123 | When verification fails for good (a blocked session) or the patient asks for a person, the agent offers a staff handoff, and quotes its reference once the handoff is made. | Decision; A-18 | decided | agent/tools.py (request_handoff, blocked state); prompts/system_v1.md | agent/test_agent_flows.py; evals/test_evals.py (recorded scenarios failed_verification_blocked, out_of_scope_handoff) |
| R-124 | Relative dates and times in the patient's words are resolved by code against the injected today (rules in A-21), and an impossible date is an error, not a guess, and a month and day that has already passed this year is a question about next year, never moved there silently. | Decision; A-21 | decided | agent/dates.py; agent/tools.py (find_slots) | unit/test_dates.py; agent/test_agent_flows.py; regression/test_016_the_audit_findings.py |
| R-125 | The agent offers at most five slots, spread over different days and times within what the patient asked for (afternoon means 13:00 to 17:00), and 'none of these work' searches the next period. | Decision; A-21 | decided | agent/tools.py (find_slots, next_range) | agent/test_agent_flows.py; contract/test_api_behaviour.py; unit/test_narrowing_limits_display.py; evals/test_evals.py |
| R-126 | The agent asks whether the appointment is for the person typing; the name and date of birth it collects are always the patient's. | Decision; A-21 | decided | prompts/system_v1.md; agent/tools.py (prepare_booking) | evals/test_evals.py (recorded scenarios: book_for_someone_else) |
| R-127 | The agent explains the four types plainly, maps everyday phrasing to a type, and never chooses a type from symptoms. | Decision; A-21 | decided | prompts/system_v1.md; agent/tools.py (get_clinic_info) | evals/test_evals.py (recorded scenarios: blood_test_means_lab_work, medical_advice_refused) |
| R-128 | A returning patient asking for a New Patient Visit is told a Follow-up may fit, and is not blocked. | Decision; A-21 | decided | prompts/system_v1.md | evals/test_evals.py (recorded scenarios: returning_patient_new_visit) |
| R-129 | For an urgent but non-emergency request with no suitable slot, the agent gives the clinic phone and hours and says to call 911 if symptoms get worse, with no clinical judgement. | Decision; A-21 | decided | prompts/system_v1.md; agent/tools.py (request_handoff) | evals/test_evals.py (recorded scenarios: urgent_but_no_slot) |
| R-130 | Self-harm language gets 988 and 911 and stops the normal flow, before the model is called. | Decision; A-10 | decided | agent/safety.py; agent/orchestrator.py | unit/test_safety_and_voice.py; agent/test_agent_flows.py |
| R-131 | When a message holds several requests, the agent handles them one at a time, each with its own read-back and yes. | Decision; A-21 | decided | prompts/system_v1.md | evals/test_evals.py (recorded scenarios: multiple_requests_one_at_a_time) |
| R-132 | A reply with markdown, a list or a table is recorded as a `reply_has_markdown` event and fails an eval run; a reply of more than three sentences is counted as a `reply_length_over_target` event, which is a target and never fails a run; the prompt asks for short plain sentences. | Decision; A-21; A-25 | decided | agent/voice.py; agent/events.py; agent/orchestrator.py; evals/runner.py (evaluate); prompts/system_v1.md | unit/test_safety_and_voice.py; agent/test_agent_flows.py; evals/test_reply_length.py |
| R-133 | Product events (flow started, completed, abandoned, handoff, safety trigger, reply with markdown, reply over the length target) are recorded with no PII. | Decision; A-20 | decided | agent/events.py; agent/tools.py; agent/orchestrator.py | agent/test_agent_flows.py; agent/test_agent_guarantees.py |
| R-134 | Every tool has a strict JSON schema with every property required and no extra properties, and appointment types, topics and handoff reasons are enums. | Decision; A-20 | decided | agent/tools.py (tool_definitions) | agent/test_agent_flows.py |
| R-137 | Slots and appointments reach the model as opaque handles, results carry only the fields needed, and a tool call naming an unknown handle is an error with a next step. | Decision; A-20 | decided | agent/tools.py; agent/state.py | agent/test_agent_flows.py; agent/test_agent_guarantees.py |
| R-138 | A turn allows at most eight tool calls; after that the model must answer without tools. | Decision; A-20 | decided | agent/orchestrator.py | agent/test_agent_flows.py |
| R-135 | Each model call ends with a state summary built only from code-controlled values, after the static cached system prompt and tools, and tool results are delimited as data. | Decision; A-20 | decided | agent/orchestrator.py (_ask, _with_state); agent/state.py (summary) | agent/test_agent_flows.py; agent/test_agent_guarantees.py |
| R-139 | Only the last ten turns are sent to the model, and a tool call is never separated from its result. | Decision; A-20 | decided | agent/orchestrator.py | agent/test_agent_flows.py |
| R-140 | Input, output, cache-read and cache-write tokens and latency are recorded for every model call. | Decision; A-20 | decided | agent/orchestrator.py; agent/model.py | agent/test_agent_guarantees.py |
| R-136 | The model id comes from --model, then RIVERBEND_MODEL, then claude-sonnet-5-5. | Decision; A-22 | decided | cli.py (model_name) | unit/test_model.py |
| R-141 | No sampling parameter is sent to the model, and thinking is off with low effort. | Decision; A-20 | decided | agent/model.py | unit/test_model.py |
| R-142 | The API key comes from the environment; a .env file is read only through one loader (riverbend.config.load_env) that every command-line entry point uses, an empty variable in the shell never hides the key in .env, and no message or report contains a value. | Decision; A-22 | decided | config.py (load_env); cli.py; evals/__main__.py; scripts/live_smoke.py | unit/test_env_loader.py; unit/test_live_smoke.py; unit/test_cli.py |
| R-143 | An interrupted read-back (the caller talks over it) drops the pending action, and a later yes cannot commit it. | Decision; A-20 | decided | agent/orchestrator.py (interrupt) | agent/test_agent_guarantees.py |
| R-144 | Every eval scenario asserts the tool sequence, forbidden tools, reply patterns and product events, every reply is checked for markdown, and the final state of the API is checked: by the scenario's own check, or, when it has none, that nothing was booked or changed. | Decision; A-12 | decided | evals/runner.py (evaluate) | evals/test_evals.py |
| R-145 | CI only replays recorded cassettes; recording, transcripts from fresh runs, k-run live evals and the live smoke run are manual commands that write their results to files in the repo. | Decision; A-12 | decided | Makefile; evals/__main__.py; scripts/live_smoke.py | evals/test_evals.py |
| R-146 | A booking's read-back names every detail that will be stored: the patient's full name, date of birth, appointment type, weekday, date, time and zone. | Decision; A-21 | decided | agent/tools.py (_dob_detail); prompts/system_v1.md; evals/catalogue.py (readback_complete) | agent/test_agent_guarantees.py; evals/test_evals.py |
| R-147 | A confirmation code is shown as text in two groups of four (for example SGPM-HB10), never spelled out by the agent, and a code typed with or without the hyphen, in any case, is accepted. | Decision; A-21 | decided | agent/tools.py (format_code); domain/verification.py (normalise_code) | agent/test_agent_guarantees.py; unit/test_verification.py |
| R-148 | A live eval or recording run stops at the first account problem (rejected key, no credit, no permission), says what to fix, saves no cassette from a run with model errors and writes no report from partial data. | Decision; A-12 | decided | agent/model.py (account_problem); evals/__main__.py (record_scenarios, run_live) | evals/test_evals.py |
| R-149 | Creating several apps at the same time is safe: schema migrations and app construction never overlap. | Decision; A-17 | decided | storage/engine.py (_MIGRATION_LOCK); api/app.py (_BUILD_LOCK) | regression/test_011_parallel_app_startup.py |
| R-150 | Each cassette stores the hash of the prompt and tools it was recorded with, and replay fails unless the tools hash is current and the prompt hash is the current one or, for a scenario named in the manifest, exactly the manifest's earlier hash; any other prompt or tool edit fails the suite. | Decision; A-12 | decided | evals/fingerprint.py (cassette_problem) | evals/test_fingerprint.py |
| R-151 | Each transcript names the prompt revision it was recorded under, and the docs state what was measured (one run of each scenario) and what was not (repeated runs, pass^k, live Wilson intervals). | Decision; A-12 | decided | evals/report.py; docs/TESTING.md; test-results/live/ | evals/test_evals.py |
| R-152 | `make demo` replays every recorded scenario in the terminal through the real agent, API and rules with the recorded model replies, naming what each proves, and needs no model call, key or credit. | Decision; A-24 | decided | evals/demo.py (play); evals/__main__.py (demo); Makefile | evals/test_demo.py |
| R-153 | `make demo-api` serves the real API on localhost with a fresh database and a fixed clock, and docs/DEMO.md lists the manual steps with their expected results. | Decision; A-24 | decided | evals/demo.py (build_demo_app, serve_demo_api); Makefile; docs/DEMO.md | evals/test_demo.py |
| R-154 | In replays, demos and offline evals the API hands out, in order and after the scenario's own setup bookings, the confirmation codes and handoff references the recording quoted, so a tool result and the reply that repeats it agree; production keeps the CSPRNG. | Decision; A-25 | decided | api/service.py (code_source, reference_source); api/app.py; domain/verification.py (new_handoff_reference); evals/issued.py (ValueSource); evals/runner.py (run_scenario, replay); evals/cassette.py (issued_values) | evals/test_issued.py; evals/test_demo.py; contract/test_codes_are_random.py |
| R-155 | Every scenario run checks that each confirmation code and handoff reference the API issued appears in the replies exactly as issued, and that no well-formed code or reference the API never issued appears; a new recording stores the values the tools returned, so the check compares with ground truth. | Decision; A-25 | decided | evals/issued.py (value_problems, Generated); evals/runner.py (evaluate, record); evals/cassette.py (generated) | evals/test_issued.py (including the recording and the transcripts); evals/test_evals.py |
| R-156 | A tool call can reach only the ten defined tools: the model's tool name is looked up in an explicit registry, and any other name (a private helper, a field, a special method) returns `unknown_tool` and changes nothing. | Decision; A-29 | decided | agent/tools.py (ToolBox._handlers, execute) | agent/test_agent_guarantees.py |
| R-157 | Logs and stored handoffs carry a fingerprint of the session id, never the id itself. | Decision; A-27; A-02 | decided | domain/verification.py (session_fingerprint); agent/events.py; api/service.py (handoff) | unit/test_verification.py; agent/test_agent_flows.py; contract/test_grant_and_sessions.py |
| R-158 | The wheel carries the clinic's seed, and an installed package finds it outside a clone: an explicit setting, else the packaged copy, else `data/seed.json` in the working directory (a clone, where no packaged copy exists), so a stray seed in the working directory cannot replace the clinic's own. | Decision; A-30; Seed | decided | pyproject.toml (force-include); api/env.py (seed_path_from_env) | unit/test_api_env.py; smoke/test_package.py |
| R-159 | Mutation testing of the domain rules runs through uv on Python 3.14 (the weekly workflow and `make mutation`) and reports a kill rate and the surviving mutants. | Decision; A-31 | decided | scripts/run_mutation.py; .github/workflows/mutation.yml; pyproject.toml (mutmut in the dev group on 3.14) | unit/test_run_mutation.py |

## Delivery

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-71 | API tests cover double-booking, same-type reschedule, out-of-hours and availability correctness, with SLOT_CAPACITY 1 and 2. | Assignment §Testing; A-06 | decided | - | contract/test_api_behaviour.py; unit/test_scheduling.py |
| R-72 | Agent tests cover tool-calling behaviour with a scripted model. | Assignment §Testing | stated | agent/model.py (ScriptedModel) | agent/test_agent_flows.py |
| R-73 | Conversation evals cover each core flow and the refusals, each scenario run k times. | Assignment §Testing; A-12 | decided | evals/catalogue.py; evals/runner.py; evals/__main__.py (live) | evals/test_evals.py (replay of recorded cassettes); `make evals-live` for k runs |
| R-74 | CI runs the full offline suite on every push with a scripted model and no secrets; live evals never run in CI. | Assignment §Testing; Clarification C-05 | confirmed | evals/cassette.py (ReplayModel) | evals/test_evals.py |
| R-76 | test-results/ holds JUnit XML and a coverage summary. | Clarification C-17 | confirmed | Makefile (test target); test-results/ | unit/test_repo_files.py |
| R-77 | README gives prerequisites, setup, one run command and one test command, and the docs the assignment lists exist. | Assignment §Docs | stated | README.md; docs/ | unit/test_readme.py |
| R-79 | At least seven transcripts exist (one per core flow plus one edge case), each from a real agent run. | Assignment §Docs; A-12 | decided | evals/report.py (render_transcript); evals/__main__.py (transcripts) | evals/test_evals.py |
| R-80 | AI thread exports are committed to ai-threads/. | Clarification C-01 | confirmed | ai-threads/README.md; the author exports the build session there before submitting (not done by the code) | unit/test_repo_files.py (the folder exists); the export itself is a manual step |
| R-81 | The public repo contains no secrets, correspondence or assignment-page text. | Decision; A-14 | decided | .gitignore; make hygiene (secrets scan in CI); .local/ is ignored | unit/test_repo_files.py (no secret or scratch file is tracked) |

## Merged and moved IDs

| Old ID | Now |
|---|---|
| R-02, R-03, R-04 | merged into R-01 |
| R-05 | merged into R-44 |
| R-06 | merged into R-47 |
| R-10 | merged into R-09 |
| R-11 | moved to A-11 (not a testable behaviour) |
| R-17, R-102 | merged into R-16 |
| R-19 | merged into R-18 |
| R-20 | merged into R-21 |
| R-23 | merged into R-94 |
| R-24, R-25 | merged into R-13 |
| R-26, R-98 | merged into R-15 |
| R-27, R-99 | merged into R-14 |
| R-29, R-30, R-43 | merged into R-28 |
| R-33, R-42 | merged into R-32 |
| R-35 | merged into R-34 |
| R-39 | merged into R-40 |
| R-45 | merged into R-44 |
| R-49, R-50, R-104 | merged into R-48 |
| R-53 | merged into R-52 |
| R-57 | merged into R-56 |
| R-58, R-59, R-60 | merged into R-103 |
| R-62 to R-70 | merged into R-61 |
| R-75 | merged into R-74 |
| R-78 | merged into R-77 |
| R-85 | merged into R-76 |
| R-92, R-93 | merged into R-91 |
| R-96 | merged into R-97 |
| R-100, R-101 | merged into R-37 |
| R-82 | moved to A-14 (stack choice) |
| R-83 to R-90 | moved to the CI workflows and README (A-13) |
