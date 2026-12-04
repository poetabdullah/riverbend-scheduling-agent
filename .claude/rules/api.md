---
paths:
  - "src/riverbend/api/**"
  - "src/riverbend/domain/**"
---
# API rules

- Routes cover R-61; every route is documented in `docs/API.md` in the same change.
- Errors use one JSON shape with a stable `code` and a human message. Validation errors, rule violations and invalid state transitions each have documented codes. HTTP status never leaks existence: wrong details and not found are identical (R-38).
- Datetimes in and out: ISO-8601 with offset in the seed zone. Reject naive datetimes with a stable code (R-103).
- Verification attempts are counted per session id carried in a header; after 3 cumulative failures (a success does not reset the count) that session is refused further verification. Never lock a record or appointment (R-37).
- Booking, reschedule and cancel are atomic: check and write under one lock; reschedule keeps the original until the new slot is secured (R-21). Commit re-checks availability (R-97).
- Confirm needs verification (R-32). Cancel sets status, keeps the record, frees the slot (R-94). The code is stable across reschedule and cannot modify a cancelled appointment (R-91, R-95).
- Settings come from the environment with documented defaults: `SLOT_CAPACITY`, `BOOKING_WINDOW_DAYS`, `MIN_NOTICE_MINUTES`.
- Response bodies contain only fields consumers need; never echo DOB back unless the route requires it.
