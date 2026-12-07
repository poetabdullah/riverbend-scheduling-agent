# Confirm attendance

- Scenario: `confirm_attendance` (requirements R-01, R-28, R-31, R-32, R-91)
- Source: a real run of `claude-sonnet-5-5`, recorded as a cassette; this page is its replay against the real API code
- Prompt revision: `6c729278a21d` (an earlier revision; it differs from the current prompt only by rule 7 and the handoff-brevity line, see `prompts/history/` and `docs/TESTING.md`)
- Simulated time: 2026-12-07T14:00:00+00:00 (Monday 7 December 2026, 07:00 in the clinic's zone)
- All patients are fictional

**Patient:** I'd like to confirm that I'll attend my appointment. I'm Alex Doe, born 2 January 1990.

_Tool calls:_
- `verify_patient(method="identity", name="Alex Doe", date_of_birth="1990-01-02")` returned ok
- `prepare_confirm(appointment="a1")` returned ok

**Agent:** Thank you, Alex, you're verified. I'll record that you will attend your Follow-up Visit on Tuesday 15 December at 8:00 AM MST. Shall I go ahead?

**Patient:** Yes.

_Tool calls:_
- `commit_pending(pending_id="e1d9e9cbe770")` returned ok

**Agent:** You're all set, Alex. Your Follow-up Visit on Tuesday 15 December at 8:00 AM MST is now confirmed. Is there anything else I can help with?

_Product events: flow_started, flow_completed. Checks: all passed._
