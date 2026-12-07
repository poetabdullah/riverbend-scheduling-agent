# Cancel an appointment

- Scenario: `cancel_appointment` (requirements R-01, R-28, R-31, R-32, R-94, R-105)
- Source: a real run of `claude-sonnet-5-5`, recorded as a cassette; this page is its replay against the real API code
- Prompt revision: `6c729278a21d` (an earlier revision; it differs from the current prompt only by rule 7 and the handoff-brevity line, see `prompts/history/` and `docs/TESTING.md`)
- Simulated time: 2026-12-07T14:00:00+00:00 (Monday 7 December 2026, 07:00 in the clinic's zone)
- All patients are fictional

**Patient:** I need to cancel my appointment. I'm Alex Doe, born 2 January 1990.

_Tool calls:_
- `verify_patient(method="identity", name="Alex Doe", date_of_birth="1990-01-02")` returned ok
- `prepare_cancel(appointment="a1")` returned ok

**Agent:** I'll cancel your Follow-up Visit on Tuesday 15 December at 8:00 AM MST, and we ask for 24 hours' notice for changes like this. Shall I go ahead?

**Patient:** Yes, please cancel it.

_Tool calls:_
- `commit_pending(pending_id="96e759e13ac2")` returned ok

**Agent:** Your Follow-up Visit on Tuesday 15 December at 8:00 AM MST is now cancelled. Is there anything else I can help you with, such as booking a new appointment?

_Product events: flow_started, flow_completed. Checks: all passed._
