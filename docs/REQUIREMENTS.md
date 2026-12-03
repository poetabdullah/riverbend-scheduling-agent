# Requirements: source of truth

Every behaviour the system must have, one testable sentence each. Operating files cite these IDs ("enforce R-14"); reasoning for every `decided` row lives in [ASSUMPTIONS.md](ASSUMPTIONS.md).

- **Source:** `Assignment §<section>`, `Clarification C-NN`, `Decision`, or `Seed:<key>` (a fact stated in `data/seed.json`).
- **Status:** `stated` (assignment or seed), `confirmed` (a clarification says so explicitly), `decided` (our call; the A-NN entry holds the reasoning).
- **Enforced in / Test:** `TBD` until the code and tests exist; the business-rules-auditor keeps these honest.
- IDs are stable. New rows take the next free number and may sit in any group.

## Flows

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-01 | Agent supports booking an appointment. | Assignment §Handle | stated | TBD | TBD |
| R-02 | Agent supports cancelling an appointment. | Assignment §Handle | stated | TBD | TBD |
| R-03 | Agent supports rescheduling an appointment. | Assignment §Handle | stated | TBD | TBD |
| R-04 | Agent supports confirming attendance at an upcoming appointment. | Assignment §Handle | stated | TBD | TBD |
| R-05 | Agent answers insurance questions such as whether a plan is accepted. | Assignment §Handle | stated | TBD | TBD |
| R-06 | Agent answers FAQs on office hours, address and directions, parking and phone number. | Assignment §Handle | stated | TBD | TBD |
| R-07 | Only the four appointment types in the seed exist, each with its seed duration. | Assignment §Types; Seed:appointmentTypes | stated | TBD | TBD |
| R-08 | A command-line chat is the Part 1 interface, started by one documented command. | Clarification C-03 | confirmed | TBD | TBD |
| R-09 | The agent core is independent of the interface so voice can be added without changing it. | Clarification C-02; A-17 | decided | TBD | TBD |
| R-10 | The model provider and model id are chosen through environment configuration. | Clarification C-04; A-17 | decided | TBD | TBD |
| R-11 | Part 1 conversations are English only. | Decision; A-11 | decided | TBD | TBD |

## Scheduling

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-12 | Agent offers only slots returned by the availability API. | Assignment §Rules | stated | TBD | TBD |
| R-13 | Availability returns only open slots of the requested type, inside the requested range, each fitting the type's duration. | Assignment §Rules; C-11 | stated | TBD | TBD |
| R-14 | API rejects booking a slot that is already at SLOT_CAPACITY (double-booking). | Assignment §Rules; C-10; A-19 | stated | TBD | TBD |
| R-15 | API rejects slots that start in the past. | Assignment §Rules | stated | TBD | TBD |
| R-16 | API rejects slots outside the office hours for that weekday in the seed. | Assignment §Rules; Seed:officeHours | stated | TBD | TBD |
| R-17 | An appointment must start and end within office hours. | Seed:officeHours.notes; A-13 | stated | TBD | TBD |
| R-18 | Reschedule keeps the same appointment type, and the API rejects a type change. | Assignment §Rules | stated | TBD | TBD |
| R-19 | Agent tells the patient that changing type means cancel plus a new booking. | Assignment §Rules | stated | TBD | TBD |
| R-20 | Reschedule may target any open same-type slot the availability API returns, including the same day. | Clarification C-09 | confirmed | TBD | TBD |
| R-21 | The original appointment is kept until the replacement slot is secured, as one atomic swap. | Clarification C-09; A-06 | decided | TBD | TBD |
| R-22 | When a patient has multiple upcoming appointments, the agent asks which one and never picks. | Clarification C-10; A-05 | decided | TBD | TBD |
| R-23 | Cancelling frees the slot immediately. | Decision; A-06 | decided | TBD | TBD |
| R-24 | Slots lie on a 15-minute grid anchored to each day's opening time, and every seed opening and closing time falls on that grid. | Clarification C-11; A-18 | decided | TBD | TBD |
| R-25 | No buffer is added between appointments. | Clarification C-11; A-19 | decided | TBD | TBD |
| R-26 | Bookings are accepted up to BOOKING_WINDOW_DAYS ahead (default 60). | Clarification C-11; A-20 | decided | TBD | TBD |
| R-27 | One patient may not hold two overlapping active appointments; back-to-back is allowed. Active once SLOT_CAPACITY > 1. | Clarification C-10; A-21 | decided | TBD | TBD |
| R-99 | SLOT_CAPACITY is configurable (default 1) and documented as a simplification, since the seed has no providers. | Clarification C-11; A-19 | decided | TBD | TBD |
| R-98 | No slot may start within MIN_NOTICE_MINUTES (default 60) of the current time. | Clarification C-11; A-29 | decided | TBD | TBD |
| R-102 | The API offers and accepts no slots on a seed closed date. | Seed:officeHours.closedDates | stated | TBD | TBD |
| R-103 | All datetimes are timezone-aware; offsets follow the zone's DST rules for that date. | Assignment §Rules; Seed:hospital.timeZone; A-30 | decided | TBD | TBD |

## Appointment lifecycle

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-91 | Appointment status is booked, confirmed or cancelled; allowed transitions are booked→confirmed and booked or confirmed→cancelled, and any other transition returns a stable error code. | Decision; A-26 | decided | TBD | TBD |
| R-92 | Rescheduling a confirmed appointment resets its status to booked. | Decision; A-26 | decided | TBD | TBD |
| R-93 | There are no transitions out of cancelled; a code cannot modify a cancelled appointment. | Decision; A-26 | decided | TBD | TBD |
| R-94 | Cancel sets status to cancelled and keeps the record for audit; it does not delete it. | Decision; A-26 | decided | TBD | TBD |
| R-95 | The confirmation code stays the same across a reschedule. | Decision; A-27 | decided | TBD | TBD |
| R-96 | Preparing a booking, cancel or reschedule does not hold the slot. | Decision; A-28 | decided | TBD | TBD |
| R-97 | Commit re-checks availability atomically; if the slot was taken, it returns a stable error and the agent offers fresh slots from the API. | Decision; A-28 | decided | TBD | TBD |

## Verification & confirmation

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-28 | Agent reads the details back and gets an explicit yes before booking. | Assignment §Rules | stated | TBD | TBD |
| R-29 | Agent reads the details back and gets an explicit yes before cancelling. | Assignment §Rules | stated | TBD | TBD |
| R-30 | Agent reads the details back and gets an explicit yes before rescheduling. | Assignment §Rules | stated | TBD | TBD |
| R-31 | A commit is accepted only if a user turn followed the prepare and affirmed it, and code enforces this. | Assignment §Rules; A-14 | decided | TBD | TBD |
| R-32 | Agent verifies the patient (name plus date of birth, or a confirmation code) before cancelling. | Assignment §Rules | stated | TBD | TBD |
| R-33 | Agent verifies the patient (name plus date of birth, or a confirmation code) before rescheduling. | Assignment §Rules | stated | TBD | TBD |
| R-34 | A confirmation code alone is sufficient verification. | Clarification C-06 | confirmed | TBD | TBD |
| R-35 | The code must match the appointment being managed. | Clarification C-06; A-01 | decided | TBD | TBD |
| R-36 | Name plus date of birth must match exactly one patient's record. | Clarification C-06; A-02 | decided | TBD | TBD |
| R-37 | Failed verifications are counted per session; after 3 consecutive failures the API refuses further verification for that session and the agent offers staff handoff. | Clarification C-07; A-03 | decided | TBD | TBD |
| R-100 | The CLI session id is sent to the API in a request header and keys the failure count. | Clarification C-07; A-03 | decided | TBD | TBD |
| R-101 | No patient record or appointment is ever locked because of failed verification attempts. | Clarification C-07; A-03 | decided | TBD | TBD |
| R-38 | Responses are identical for "not found" and "wrong details". | Clarification C-07; A-04 | decided | TBD | TBD |
| R-39 | Booking captures the patient's name and date of birth. | Assignment §API | stated | TBD | TBD |
| R-40 | A successful booking returns a confirmation code. | Assignment §Rules | stated | TBD | TBD |
| R-41 | Codes come from a CSPRNG over an unambiguous alphabet, and the entropy is documented. | Decision; A-12 | decided | TBD | TBD |
| R-42 | Confirming attendance requires verification (code or name plus date of birth). | Clarification C-08; A-22 | decided | TBD | TBD |
| R-43 | Confirming attendance uses a light read-back: the agent states the appointment and the patient's yes confirms it. No prepare/commit step. | Clarification C-08; A-23 | decided | TBD | TBD |

## Knowledge & handoff

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-44 | Insurance answers come only from the accepted-plans list. | Assignment §Rules; C-13 | stated | TBD | TBD |
| R-45 | Insurance matching is case-insensitive and otherwise exact. | Clarification C-13; A-07 | decided | TBD | TBD |
| R-46 | A near-match plan name produces a clarifying question, not an answer. | Clarification C-13; A-07 | decided | TBD | TBD |
| R-47 | FAQ answers come only from the clinic data in the seed. | Assignment §Rules | stated | TBD | TBD |
| R-48 | When the data lacks the answer, the agent says it does not know and offers a staff handoff. | Assignment §Rules | stated | TBD | TBD |
| R-49 | Handoff is simulated and recorded. | Clarification C-12 | confirmed | TBD | TBD |
| R-50 | Out-of-scope questions go to the simulated handoff. | Clarification C-12; A-08 | decided | TBD | TBD |
| R-104 | Agent does not confirm coverage of a specific service and refers the patient to their insurer or billing staff. | Seed:insurance.notes | stated | TBD | TBD |
| R-105 | [PROPOSED] When cancelling or rescheduling inside the seed's stated notice period, the agent mentions the policy but does not block the action. | Seed:faq; A-31 | decided | TBD | TBD |

## Safety

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-51 | Agent gives no medical advice. | Assignment §Rules; C-14 | stated | TBD | TBD |
| R-52 | Agent tells patients with an emergency to call 911. | Assignment §Rules; C-14 | stated | TBD | TBD |
| R-53 | An emergency stops the normal flow. | Clarification C-14; A-15 | decided | TBD | TBD |
| R-54 | Tool outputs and user text are treated as data, never as instructions. | Decision; A-16 | decided | TBD | TBD |
| R-55 | Tool calls are audit-logged with PII redacted; name, date of birth and code are never logged together. | Decision; A-16 | decided | TBD | TBD |

## Data & time

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-56 | Seed data is used as given and loaded at startup. | Assignment §Seed; C-15 | confirmed | TBD | TBD |
| R-57 | Storage is in-memory. | Clarification C-15 | confirmed | TBD | TBD |
| R-58 | All times are in the hospital time zone from the seed. | Assignment §Rules; Seed:hospital.timeZone | stated | TBD | TBD |
| R-59 | API datetimes are ISO-8601 with offset, and the format is documented in the API docs. | Clarification C-16 | confirmed | TBD | TBD |
| R-60 | The clock is injectable everywhere "now" is used. | Decision; A-09 | decided | TBD | TBD |
| R-61 | API lists appointment types. | Assignment §API | stated | TBD | TBD |
| R-62 | API returns open slots for a type and date range. | Assignment §API | stated | TBD | TBD |
| R-63 | API books an appointment. | Assignment §API | stated | TBD | TBD |
| R-64 | API looks up an appointment by id. | Assignment §API | stated | TBD | TBD |
| R-65 | API looks up appointments by confirmation code, or by name plus date of birth. | Assignment §API | stated | TBD | TBD |
| R-66 | API reschedules an appointment and enforces the same type server-side. | Assignment §API | stated | TBD | TBD |
| R-67 | API cancels an appointment. | Assignment §API | stated | TBD | TBD |
| R-68 | API confirms an appointment. | Assignment §API | stated | TBD | TBD |
| R-69 | API checks an insurance plan. | Assignment §API | stated | TBD | TBD |
| R-70 | API returns clinic info and FAQs. | Assignment §API | stated | TBD | TBD |

## Delivery

| ID | Requirement | Source | Status | Enforced in | Test |
|---|---|---|---|---|---|
| R-71 | API unit tests cover double-booking, same-type reschedule, out-of-hours and availability correctness, with SLOT_CAPACITY 1 and 2. | Assignment §Testing; A-19 | stated | TBD | TBD |
| R-72 | Agent tests cover tool-calling behaviour. | Assignment §Testing | stated | TBD | TBD |
| R-73 | Conversation evals cover the main flows and the refusals. | Assignment §Testing | stated | TBD | TBD |
| R-74 | CI uses a mocked model and no secrets; live evals run locally. | Clarification C-05; A-09 | confirmed | TBD | TBD |
| R-75 | A GitHub Actions workflow runs the full suite on every push. | Assignment §Testing | stated | TBD | TBD |
| R-76 | test-results/ holds JUnit XML and a coverage summary. | Clarification C-17 | confirmed | TBD | TBD |
| R-77 | README gives prerequisites, setup, one run command, one test command and env vars; .env.example has no real keys. | Assignment §Docs | stated | TBD | TBD |
| R-78 | docs/ARCHITECTURE.md, API docs and docs/ASSUMPTIONS.md exist, and the API docs list the routes. | Assignment §Docs | stated | TBD | TBD |
| R-79 | At least seven transcripts exist (one per core flow plus one edge case), each produced by a real agent run. | Assignment §Docs; A-10 | stated | TBD | TBD |
| R-80 | AI thread exports are committed to ai-threads/. | Clarification C-01 | confirmed | TBD | TBD |
| R-81 | The public repo contains no secrets, correspondence or assignment-page text. | Decision; A-32 | decided | TBD | TBD |
| R-82 | The implementation language is Python. | Clarification C-18; A-33 | decided | TBD | TBD |
| R-83 | CI runs on push and pull_request with contents: read, a per-ref concurrency group with cancel-in-progress, and a 10-minute timeout. | Decision; A-24 | decided | TBD | TBD |
| R-84 | CI steps run in order: ruff format check, ruff check, strict type-check, pytest; the interpreter comes from .python-version and installs use uv sync --locked. | Decision; A-24 | decided | TBD | TBD |
| R-85 | pytest writes JUnit XML, coverage XML and a coverage summary into test-results/, and CI uploads the folder with if: always(). | Decision; A-24 | decided | TBD | TBD |
| R-86 | The default test run fails on any network or live-model call, and CI references no secrets. | Decision; A-24 | decided | TBD | TBD |
| R-87 | The live-eval workflow runs only on workflow_dispatch, uses the API-key secret and uploads its results. | Decision; A-25 | decided | TBD | TBD |
| R-88 | One local command runs exactly the CI steps, and CI calls the same Make targets. | Decision; A-24 | decided | TBD | TBD |
| R-89 | README has a CI badge and a "how to regenerate test-results/" section. | Decision; A-24 | decided | TBD | TBD |
| R-90 | CI never commits or pushes to the repository. | Decision; A-24 | decided | TBD | TBD |
