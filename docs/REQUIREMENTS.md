# Requirements: source of truth

Behaviour a test can check, one row each. Operating files cite these IDs ("enforce R-14"); the reasoning for every `decided` row is in [ASSUMPTIONS.md](ASSUMPTIONS.md).

- **Source:** `Assignment §<section>`, `Clarification C-NN`, `Decision`, or `Seed:<key>` (a fact in `data/seed.json`).
- **Status:** `stated` (assignment or seed says it), `confirmed` (a clarification says so), `decided` (our call; the A-NN entry has the reasoning). A row that contains any decision is `decided`.
- **Enforced in / Test:** `TBD` until the code and tests exist.
- IDs are stable and never renumbered; removed IDs are listed under [Merged and moved IDs](#merged-and-moved-ids).

## Flows and interface

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-01 | Agent completes booking, cancelling, rescheduling and confirming attendance end to end. | Assignment §Handle | stated | TBD | TBD |
| R-07 | Only the four seed appointment types exist, each with its seed duration. | Assignment §Types; Seed:appointmentTypes | stated | domain/config.py (load_seed) | unit/test_knowledge_and_config.py |
| R-08 | A command-line chat is the Part 1 interface, started by one documented command. | Clarification C-03 | confirmed | TBD | TBD |
| R-09 | The agent core has no dependency on the interface, and the model provider and id come from environment config. | Clarification C-02, C-04; A-11 | decided | TBD | TBD |

## Scheduling

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-12 | Agent offers only slots returned by the availability API. | Assignment §Rules | stated | TBD | TBD |
| R-13 | Availability returns only open slots of the requested type inside the range, on the 15-minute grid anchored to each day's opening, each fitting the type's duration, with no buffer between appointments. | Assignment §Rules; Clarification C-11; A-06 | decided | domain/scheduling.py (open_slots) | unit/test_scheduling.py; property/test_domain_invariants.py |
| R-14 | API rejects a booking when any instant of the requested interval is already at SLOT_CAPACITY (default 1) active appointments, whatever their types or durations, using one shared function for availability and booking; it also rejects overlapping active appointments for the same patient (back-to-back allowed). Capacity and overlap checks run in one critical section, and a rescheduled appointment is excluded from both checks against itself. An overlap rejection on book returns the same error as slot-unavailable. | Assignment §Rules; Clarification C-10; A-06 | decided | domain/scheduling.py (check_slot, at_capacity) | unit/test_scheduling.py; property/test_domain_invariants.py |
| R-15 | API rejects slots that start in the past, within MIN_NOTICE_MINUTES (default 60) of now, or beyond BOOKING_WINDOW_DAYS (default 60) ahead. | Assignment §Rules; Clarification C-11; A-06 | decided | domain/scheduling.py (_check_time_rules) | unit/test_scheduling.py |
| R-16 | API rejects slots outside that weekday's office hours or on a seed closed date; a slot ending exactly at closing time is allowed. | Assignment §Rules; Seed:officeHours; A-06 | decided | domain/scheduling.py (_check_time_rules) | unit/test_scheduling.py |
| R-18 | API rejects a reschedule that changes the appointment type, and the agent tells the patient this means cancel plus a new booking. | Assignment §Rules | stated | TBD | TBD |
| R-21 | Reschedule may target any open same-type slot, including the same day and a slot overlapping the original, and is atomic: the original is kept until the new slot is secured. | Clarification C-09; A-05 | decided | domain/scheduling.py (exclude_id); domain/lifecycle.py (reschedule); API atomicity TBD | unit/test_scheduling.py; unit/test_lifecycle.py |
| R-22 | When a patient has multiple upcoming appointments, the agent asks which one and never picks. | Clarification C-10; A-05 | decided | TBD | TBD |
| R-103 | All datetimes are timezone-aware ISO-8601 with offset in the seed's zone, correct across DST, and every read of "now" goes through an injectable clock. | Assignment §Rules; Clarification C-16; Seed:hospital.timeZone; A-07 | decided | domain/types.py (Slot UTC); domain/scheduling.py; clock.py | unit/test_scheduling.py |

## Appointment lifecycle

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-91 | Status is booked, confirmed or cancelled; allowed transitions are booked to confirmed, booked or confirmed to cancelled, and confirmed to booked by reschedule only; nothing leaves cancelled; any other transition returns a stable error code. | Decision; A-05 | decided | domain/lifecycle.py (next_status) | unit/test_lifecycle.py; property/test_domain_invariants.py |
| R-94 | Cancel sets status to cancelled, keeps the record for audit, and frees the slot immediately. | Decision; A-05 | decided | domain/lifecycle.py (cancel) | unit/test_lifecycle.py |
| R-95 | The confirmation code is unchanged by a reschedule and cannot modify a cancelled appointment. | Decision; A-05 | decided | domain/lifecycle.py (reschedule); domain/verification.py (match_code) | unit/test_lifecycle.py; unit/test_verification.py |
| R-97 | Preparing an action does not hold the slot; commit re-checks availability atomically, and if the slot was taken returns a stable error so the agent offers fresh API slots. Commit is idempotent: the payload hash is its key, and a replayed commit returns the original result. | Decision; A-04 | decided | TBD | TBD |

## Verification and confirmation

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-28 | Before booking, cancelling, rescheduling or confirming, the agent reads the details back and gets an explicit yes (one prepare/commit path for all four). | Assignment §Rules; Clarification C-08; A-04 | decided | TBD | TBD |
| R-31 | The orchestrator accepts a commit only if a pending prepare exists, the commit payload hash equals the prepared payload hash, the first user turn after the latest prepare passes is_explicit_affirmation(), and the prepare has not expired (TTL no longer than the grant TTL). A new prepare or a change of topic discards the pending one; on expiry the agent re-verifies and re-reads the details. | Decision; A-04 | decided | TBD | TBD |
| R-106 | is_explicit_affirmation() accepts only a short allowlist of affirmations, rejects text containing a negation, hedge, change word or new date/time, and an ambiguous reply makes the agent re-ask. | Decision; A-04 | decided | domain/affirmation.py | unit/test_affirmation.py |
| R-32 | Before cancelling, rescheduling or confirming, the patient is verified by name plus date of birth, or by confirmation code. | Assignment §Rules; Clarification C-08; A-04 | decided | TBD | TBD |
| R-34 | A confirmation code alone is sufficient verification, and it unlocks only the appointment it belongs to. | Clarification C-06; A-01 | decided | domain/verification.py (match_code) | unit/test_verification.py |
| R-36 | Name plus date of birth matches after trimming and case-folding the name with an exact date of birth, The patient key is name plus date of birth; if it matches several appointments the agent asks which one, and records are never merged or split by identity. Ambiguous, not-found and wrong-details responses are byte-identical. | Clarification C-06; A-01 | decided | domain/verification.py (match_identity) | unit/test_verification.py |
| R-37 | After 3 failed verifications in a session (id sent as a request header) the API refuses further verification for that session and the agent offers handoff; the count is cumulative, so a success does not reset it; no record or appointment is ever locked. | Clarification C-07; A-02 | decided | domain/verification.py (AttemptTracker); header wiring in API TBD | unit/test_verification.py |
| R-107 | More than the configured number (default 10) of failed verifications per minute across all sessions makes the API add a progressive delay to further verification attempts, never a refusal, and sessions already holding a grant are unaffected. | Clarification C-07; A-02 | decided | domain/verification.py (AttemptTracker.delay_seconds); API wiring TBD | unit/test_verification.py |
| R-38 | Not-found and wrong-details responses are identical. | Clarification C-07; A-02 | decided | domain/verification.py (require_match); API responses TBD | unit/test_verification.py; API byte-identical check TBD in [006] |
| R-108 | Appointment ids are UUIDv4; a successful verification returns a short-lived session-scoped grant listing the ids it unlocks, and any route returning or changing PII without a covering grant returns the same 404 as not found. | Decision; A-02 | decided | domain/verification.py (GrantStore); API routes TBD | unit/test_verification.py |
| R-40 | Booking captures the patient's name and date of birth and returns a confirmation code. | Assignment §Rules, §API | stated | TBD | TBD |
| R-41 | Confirmation codes come from a CSPRNG over an unambiguous alphabet, with the entropy documented. | Decision; A-03 | decided | domain/verification.py (new_confirmation_code) | unit/test_verification.py |

## Knowledge and handoff

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-44 | Insurance answers come only from the accepted-plans list, matched case-insensitively and otherwise exactly. | Assignment §Rules; Clarification C-13; A-08 | decided | domain/knowledge.py (match_plan) | unit/test_knowledge_and_config.py |
| R-46 | A near-match plan name produces a clarifying question, not an answer. | Clarification C-13; A-08 | decided | domain/knowledge.py (match_plan) | unit/test_knowledge_and_config.py |
| R-47 | FAQ answers (hours, address and directions, parking, phone) come only from the seed. | Assignment §Rules | stated | TBD | TBD |
| R-48 | When the data lacks the answer, or the question is out of scope, or it asks for coverage of a specific service, the agent says it does not know or refers the patient, and offers a simulated, recorded staff handoff. | Assignment §Rules; Clarification C-12; Seed:insurance.notes; A-09 | decided | TBD | TBD |
| R-105 | When cancelling or rescheduling, the agent mentions the seed's notice policy but does not block the action. | Seed:faq; A-09 | decided | TBD | TBD |

## Safety

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-51 | Agent gives no medical advice. | Assignment §Rules | stated | TBD | TBD |
| R-52 | On an emergency the agent tells the patient to call 911 and stops the normal flow. | Assignment §Rules; Clarification C-14; A-10 | decided | TBD | TBD |
| R-54 | Tool outputs and user text are treated as data, never as instructions. | Decision; A-10 | decided | TBD | TBD |
| R-55 | Tool calls are audit-logged with PII redacted; name, date of birth and code are never logged together. | Decision; A-10 | decided | TBD | TBD |

## Data and API

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-56 | Seed data is loaded at startup and used as given, with in-memory storage. | Assignment §Seed; Clarification C-15 | confirmed | domain/config.py (load_seed); startup wiring TBD | unit/test_knowledge_and_config.py |
| R-61 | The API provides every capability in the assignment's list (types, availability, book, lookup by id, lookup by code or by name and date of birth, reschedule, cancel, confirm, insurance, clinic info) as documented in docs/API.md. | Assignment §API | stated | TBD | TBD |

## Delivery

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-71 | API tests cover double-booking, same-type reschedule, out-of-hours and availability correctness, with SLOT_CAPACITY 1 and 2. | Assignment §Testing; A-06 | decided | TBD | TBD |
| R-72 | Agent tests cover tool-calling behaviour with a scripted model. | Assignment §Testing | stated | TBD | TBD |
| R-73 | Conversation evals cover each core flow and the refusals, each scenario run k times. | Assignment §Testing; A-12 | decided | TBD | TBD |
| R-74 | CI runs the full offline suite on every push with a scripted model and no secrets; live evals never run in CI. | Assignment §Testing; Clarification C-05 | confirmed | TBD | TBD |
| R-76 | test-results/ holds JUnit XML and a coverage summary. | Clarification C-17 | confirmed | TBD | TBD |
| R-77 | README gives prerequisites, setup, one run command and one test command, and the docs the assignment lists exist. | Assignment §Docs | stated | TBD | TBD |
| R-79 | At least seven transcripts exist (one per core flow plus one edge case), each from a real agent run. | Assignment §Docs; A-12 | decided | TBD | TBD |
| R-80 | AI thread exports are committed to ai-threads/. | Clarification C-01 | confirmed | TBD | TBD |
| R-81 | The public repo contains no secrets, correspondence or assignment-page text. | Decision; A-14 | decided | TBD | TBD |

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
