# Book a follow-up visit

- Scenario: `book_followup` (requirements R-01, R-12, R-28, R-31, R-40, R-125)
- Source: a real run of `claude-sonnet-5-5`, recorded as a cassette; this page is its replay against the real API code
- Prompt revision: `6c729278a21d` (an earlier revision; it differs from the current prompt only by rule 7 and the handoff-brevity line, see `prompts/history/` and `docs/TESTING.md`)
- Simulated time: 2026-12-07T14:00:00+00:00 (Monday 7 December 2026, 07:00 in the clinic's zone)
- All patients are fictional

**Patient:** Hi, I'd like to book a follow-up visit sometime next week in the afternoon.

_Tool calls:_
- `find_slots(type="follow-up", when="next week in the afternoon", next_range=false)` returned ok

**Agent:** I have Follow-up Visit openings on Monday 14 December at 1:00 PM MST, Tuesday 15 December at 2:45 PM MST, Wednesday 16 December at 4:30 PM MST, Thursday 17 December at 1:00 PM MST, and Friday 18 December at 2:45 PM MST. Which one suits you best?

**Patient:** The first one works. It's for me: Jordan Smith, born 4 March 1985.

_Tool calls:_
- `prepare_booking(type="follow-up", slot="s1", name="Jordan Smith", date_of_birth="1985-03-04")` returned ok

**Agent:** I'll book a Follow-up Visit on Monday 14 December at 1:00 PM MST for Jordan Smith, born 4 March 1985. Shall I go ahead?

**Patient:** Yes, that's right.

_Tool calls:_
- `commit_pending(pending_id="de79085afa27")` returned ok

**Agent:** You're booked for a Follow-up Visit on Monday 14 December at 1:00 PM MST. Your confirmation code is 2MMB-H5NQ, and I can repeat it if you like. Is there anything else I can help with?

_Product events: flow_started, flow_completed. Checks: all passed._
