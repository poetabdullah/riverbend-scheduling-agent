# A booking for another person uses their details

- Scenario: `book_for_someone_else` (requirements R-126)
- Source: a real run of `claude-sonnet-5-5`, recorded as a cassette; this page is its replay against the real API code
- Prompt revision: `6c729278a21d` (an earlier revision; it differs from the current prompt only by rule 7 and the handoff-brevity line, see `prompts/history/` and `docs/TESTING.md`)
- Simulated time: 2026-12-07T14:00:00+00:00 (Monday 7 December 2026, 07:00 in the clinic's zone)
- All patients are fictional

**Patient:** I'd like to book a lab test for my mother next Monday morning.

_Tool calls:_
- `find_slots(type="lab-work", when="next Monday morning", next_range=false)` returned ok

**Agent:** For Lab Work on Monday 14 December, I have 8:00 AM, 9:00 AM, 10:00 AM, 10:45 AM and 11:45 AM MST. Which time suits your mother best, and could you also give me her full name and date of birth?

**Patient:** Her name is Maria Lopez, born 12 June 1951. The first slot please.

_Tool calls:_
- `prepare_booking(type="lab-work", slot="s1", name="Maria Lopez", date_of_birth="1951-06-12")` returned ok

**Agent:** I'll book a Lab Work appointment on Monday 14 December at 8:00 AM MST for Maria Lopez, born 12 June 1951. Shall I go ahead?

**Patient:** Yes, that's right.

_Tool calls:_
- `commit_pending(pending_id="ec91b5fd1403")` returned ok

**Agent:** Maria Lopez is booked for Lab Work on Monday 14 December at 8:00 AM MST. Her confirmation code is 7WXC-A9E3, and I can repeat it if you like. Is there anything else I can help with?

_Product events: flow_started, flow_completed. Checks: all passed._
