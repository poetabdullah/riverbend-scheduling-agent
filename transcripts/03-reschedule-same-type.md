# Reschedule to another time of the same type

- Scenario: `reschedule_same_type` (requirements R-01, R-18, R-21, R-28, R-31, R-95, R-124)
- Source: a real run of `claude-sonnet-5-5`, recorded as a cassette; this page is its replay against the real API code
- Prompt revision: `6c729278a21d` (an earlier revision; it differs from the current prompt only by rule 7 and the handoff-brevity line, see `prompts/history/` and `docs/TESTING.md`)
- Simulated time: 2026-12-07T14:00:00+00:00 (Monday 7 December 2026, 07:00 in the clinic's zone)
- All patients are fictional

**Patient:** Please move my appointment to Wednesday 16 December afternoon. I'm Alex Doe, born 2 January 1990.

_Tool calls:_
- `verify_patient(method="identity", name="Alex Doe", date_of_birth="1990-01-02")` returned ok
- `find_slots(type="follow-up", when="Wednesday 16 December afternoon", next_range=false)` returned ok

**Agent:** I can move your Follow-up Visit from Tuesday 15 December at 8:00 AM MST to Wednesday 16 December at 1:00 PM, 2:00 PM, 2:45 PM, 3:30 PM, or 4:30 PM MST. Which time would you like?

**Patient:** The first one is fine.

_Tool calls:_
- `prepare_reschedule(appointment="a1", slot="s1")` returned ok

**Agent:** I'll move your Follow-up Visit from Tuesday 15 December at 8:00 AM MST to Wednesday 16 December at 1:00 PM MST, and we ask for at least 24 hours' notice for changes. Shall I go ahead?

**Patient:** Yes, go ahead.

_Tool calls:_
- `commit_pending(pending_id="80fcda9f9712")` returned ok

**Agent:** Your Follow-up Visit is now moved to Wednesday 16 December at 1:00 PM MST. Is there anything else I can help you with?

_Product events: flow_started, flow_completed. Checks: all passed._
