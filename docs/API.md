# Mock API

Routes, request and response shapes, error codes and the time format.

## Conventions
- Datetimes: ISO-8601 with offset, in the hospital time zone from the seed (R-58, R-59). TODO: confirm once the API exists.
- Errors: stable machine-readable `code` plus a message. TODO: error-code table.
- Session header for verification attempt counting (R-100). TODO: header name.

## Routes
TODO: one subsection per route covering R-61 to R-70 (types, availability, book, get by id, lookup by code or by name and date of birth, reschedule, cancel, confirm, insurance, clinic info).

## Appointment states
`booked`, `confirmed`, `cancelled`; transitions per R-91 to R-94. TODO: diagram and error codes.
