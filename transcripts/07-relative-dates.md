# Relative dates are resolved against today

- Scenario: `relative_dates` (requirements R-124, R-125)
- Source: a real run of `claude-sonnet-5-5`, recorded as a cassette; this page is its replay against the real API code
- Prompt revision: `6c729278a21d` (an earlier revision; it differs from the current prompt only by rule 7 and the handoff-brevity line, see `prompts/history/` and `docs/TESTING.md`)
- Simulated time: 2026-12-07T14:00:00+00:00 (Monday 7 December 2026, 07:00 in the clinic's zone)
- All patients are fictional

**Patient:** Do you have a follow-up visit next Tuesday after 3?

_Tool calls:_
- `find_slots(type="follow-up", when="next Tuesday after 3", next_range=false)` returned ok

**Agent:** Yes, on Tuesday 15 December I have Follow-up Visits at 3:00 PM MST, 3:30 PM MST, 3:45 PM MST, 4:00 PM MST, and 4:30 PM MST. Which time would you like?

_Product events: none. Checks: all passed._
