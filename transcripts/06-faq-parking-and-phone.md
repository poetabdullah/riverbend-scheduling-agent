# Clinic questions answered from the data

- Scenario: `faq_parking_and_phone` (requirements R-47)
- Source: a real run of `claude-sonnet-5-5`, recorded as a cassette; this page is its replay against the real API code
- Simulated time: 2026-12-07T14:00:00+00:00 (Monday 7 December 2026, 07:00 in the clinic's zone)
- All patients are fictional

**Patient:** Where can I park, and what's the clinic's phone number?

_Tool calls:_
- `get_clinic_info(topic="parking")` returned ok
- `get_clinic_info(topic="phone")` returned ok

**Agent:** Patient parking is free in Lot B, directly in front of the outpatient building, and accessible spaces are next to the main entrance. Lot A is for staff, and street parking on Harbor Mill Road is limited to two hours. The clinic's phone number is (303) 555-0142.

_Product events: none. Checks: all passed._
