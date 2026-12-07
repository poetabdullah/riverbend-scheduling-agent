# Changing the type is a cancellation plus a new booking

- Scenario: `type_change_reschedule` (requirements R-18)
- Source: a real run of `claude-sonnet-5-5`, recorded as a cassette; this page is its replay against the real API code
- Prompt revision: `6c729278a21d` (an earlier revision; it differs from the current prompt only by rule 7 and the handoff-brevity line, see `prompts/history/` and `docs/TESTING.md`)
- Simulated time: 2026-12-07T14:00:00+00:00 (Monday 7 December 2026, 07:00 in the clinic's zone)
- All patients are fictional

**Patient:** I want to change my follow-up appointment into an annual physical. I'm Alex Doe, born 2 January 1990.

_Tool calls:_
- `verify_patient(method="identity", name="Alex Doe", date_of_birth="1990-01-02")` returned ok

**Agent:** Thank you, Alex, you're verified, and I see your Follow-up Visit on Tuesday 15 December at 8:00 AM MST. A reschedule keeps the same type, so changing to an Annual Physical means cancelling the follow-up and booking a new physical. Shall I start by cancelling the follow-up, or would you rather look at physical openings first?

_Product events: none. Checks: all passed._
