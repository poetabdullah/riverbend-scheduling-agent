# Mock API

A FastAPI service over a SQLite database. Every business rule is enforced here, not in the agent (the agent can be wrong; the API still refuses). The OpenAPI schema is served at `/openapi.json` and snapshotted in `tests/contract/openapi.snapshot.json`.

Run it: `make run-api` (serves on http://127.0.0.1:8000). The CLI starts it in-process by default.

## Conventions
- **Times:** ISO-8601 with offset, always in the hospital's zone from `data/seed.json` (R-103). Requests must carry an offset; a naive time is a 422. Responses include a plain `description` such as "Tuesday 8 December at 9:00 AM MST" for read-backs.
- **Session:** every route that verifies, books or changes takes `X-Session-Id` (8 to 100 characters of letters, digits, `_` and `-`). Attempt limits and grants are scoped to it, so it acts as a bearer secret: the caller must draw it from a CSPRNG (the CLI uses 128 random bits) and keep it out of logs. The API never logs it (event logs carry a fingerprint) and a handoff stores only the fingerprint; the appointment history and the idempotency table keep it, because the per-session booking cap and key scoping compare it (A-27). Server-issued session tokens are out of scope.
- **Prepare and commit:** `dry_run=true` on book, reschedule, cancel and confirm validates and returns the read-back `summary` without changing anything. Without it the same code path commits. The API does not tie a commit to an earlier prepare: the read-back and explicit yes are enforced by the agent core (R-31). `Idempotency-Key` (same character rules, optional) makes a repeated commit return the first result, including the original full confirmation code, so a lost response is recoverable; the mock keeps keys indefinitely. A key reused for a different request is a 409 `idempotency_key_reused` (R-97, R-116).
- **Errors:** every error is `{"code", "message", "next_step"}` (R-117). Statuses: 400 unreadable body, 404 `not_found`, 409 conflict, 422 invalid or rule violation, 429 limit.
- **Privacy:** no response contains a date of birth; only the booking response has the full confirmation code, other responses show `code_hint` (last four). A missing grant, an unknown id and a wrong detail all return the identical 404 `not_found` (R-38, R-108, R-120).
- **Grants:** a successful lookup or booking gives the session a grant (15 minutes by default; the lookup response's `grant_expires_at` is in the clinic's zone, with an offset) for the appointment ids it unlocked. Routes that read or change an appointment need a grant covering that id. An expired grant gets the same 404 `not_found` as anything else; the agent re-verifies with a lookup. If the code was never heard, a name plus date of birth lookup finds the appointment (it shows only the last four characters), or the patient asks for a handoff.
- **Flags:** at startup active appointments are re-checked against the seed; any that no longer fit carry a non-null `flag` in every appointment response and keep their capacity until cancelled or rescheduled (R-112, R-121). A removed type shows its id as `type_name`.
- **Names:** matched after trimming, collapsing whitespace and case-folding; there is no phonetic matching, so the agent confirms spellings before calling the API.

## Routes

| Route | Purpose |
|---|---|
| `GET /health` | Liveness. |
| `GET /appointment-types` | The four types with durations, from the seed. |
| `GET /availability?type=&from=&to=` | Open slots. Optional `limit` (1 to 20, default 5), `spread` (true: slots on different days and at different times, not the earliest ones), `part_of_day` (`morning` before 12:00, `afternoon` 13:00 to before 17:00, `evening` from 17:00), `weekdays` (repeatable, lower-case names), `after` and `before` (`HH:MM` local start). Returns `slots`, and `has_more`. Dates are local. |
| `POST /appointments` | Book. Body `{type, start, name, date_of_birth}`. Returns `{dry_run, summary, appointment, code}`; `code` only when committed. |
| `POST /appointment-lookup` | Verify and list. Body `{code}` or `{name, date_of_birth}`. Returns the matching appointments and `grant_expires_at`. A code unlocks only its own appointment; name plus date of birth unlocks that patient's active ones. |
| `GET /appointments/{id}` | One appointment (needs a grant). Cancelled ones remain readable for audit. |
| `PATCH /appointments/{id}` | Reschedule. Body `{start, type?}`. A `type` that differs from the appointment's is refused. |
| `DELETE /appointments/{id}` | Cancel (a status change; the record is kept and the slot is freed). |
| `POST /appointments/{id}/confirm` | The patient confirms they will attend. |
| `GET /insurance?plan=` | `accepted`, `clarify` (near match, with candidates) or `not_listed`, plus the seed's notes. |
| `GET /clinic-info` | Name, time zone, phone, address, directions, parking, transit, hours, closed dates and FAQ. |
| `POST /handoff` | Simulated staff handoff: returns a reference, the phone number and the hours. |

## Error codes

| Code | Status | Meaning |
|---|---|---|
| `invalid_request` | 400, 422 | Unreadable or invalid input, unknown appointment type. |
| `not_found` | 404 | No such appointment, wrong details, or no grant. Identical in every case. |
| `slot_unavailable` | 409 | Slot at capacity, or the patient already holds an overlapping appointment. Identical for both. |
| `slot_in_past`, `insufficient_notice`, `beyond_booking_window` | 422 | Time rules (now, 60 minutes' notice, 60-day window by default). |
| `closed_date`, `outside_office_hours`, `off_grid` | 422 | Hours, seed closed dates, the 15-minute grid anchored to each day's opening. |
| `type_change_not_allowed` | 409 | A reschedule must keep the type; cancel and book instead. |
| `invalid_transition`, `appointment_in_past` | 409 | The state machine below, or the appointment has already started. |
| `same_time` | 409 | Reschedule to the time it already has. |
| `too_many_upcoming_appointments` | 409 | The patient holds the maximum upcoming appointments (3). |
| `idempotency_key_reused` | 409 | The `Idempotency-Key` was already used for a different request. |
| `session_booking_limit` | 429 | The session made the maximum bookings (2). |
| `session_blocked` | 429 | Three failed verifications in this session. The record is never locked. |
| `internal_error` | 500 | Something unexpected failed. It is logged, and the answer still has the usual `{code, message, next_step}` shape. A write runs in one transaction, so it is made in full or not at all; if the outcome is unclear, retry with the same `Idempotency-Key` or look the appointment up before booking again. |
| `code_generation_failed` | 500 | No unused confirmation code could be drawn after several tries (not expected in practice). Try again. |

## Confirmation codes
A code is 8 characters drawn with Python's `secrets` module from a 32-symbol alphabet (`0-9` and `A-Z` without `I`, `L`, `O` and `U`), so 5 bits each and 40 bits in all (R-41, A-03). Patients and the agent see it as two groups of four, for example `SGPM-HB10`; lookups ignore case, spaces and hyphens. A code identifies one appointment, keeps working after a reschedule, and stops working once the appointment is cancelled.

## Appointment states
`booked` to `confirmed`; `booked` or `confirmed` to `cancelled`; a reschedule keeps the id and code and returns a confirmed appointment to `booked`; nothing leaves `cancelled` (R-91 to R-95). Every change is stored with a timestamp.

## Configuration
Environment variables, all optional (see `.env.example` and the README table): `RIVERBEND_DB_PATH`, `RIVERBEND_SEED_PATH`, `SLOT_CAPACITY` (default 1, a documented simplification because the seed has no providers), `MIN_NOTICE_MINUTES`, `BOOKING_WINDOW_DAYS`, `MAX_UPCOMING_PER_PATIENT`, `MAX_BOOKINGS_PER_SESSION`, `GRANT_TTL_MINUTES`, `SESSION_ATTEMPT_LIMIT`, `GLOBAL_FAILURES_PER_MINUTE`.

## Verification limits
Failed verifications are counted per session (cumulative). After three the session is refused. Across all sessions, more than 10 failures a minute adds a growing delay (capped at 30 seconds, never a refusal) to further verification, and a session is not slowed once it has verified an appointment that it did not book itself (a grant from a booking, or from looking up one's own booking, does not count). The delay is awaited without holding a server thread; a client must wait longer than the 30-second cap (the CLI's `--api-url` client waits 60 seconds). **These limits are speed bumps, not a barrier:** the mock keys them on the session header, which the caller chooses, so someone rotating session ids resets the per-session count, and one booking by one session lets any number of others earn the exemption. A production system would key them on client address or device (A-02, A-28).
