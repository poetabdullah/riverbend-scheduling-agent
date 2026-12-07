# What the recorded live run shows

Generated offline from the committed cassettes (`make recorded-summary`); no model is called.

- One recorded run of each of 24 scenarios (k = 1), model `claude-sonnet-5-5`. Each run passed its checks when recorded, and every cassette replays and passes in CI.
- Prompt revisions: 4 under `3a6c0e33a1e5`, 18 under `6c729278a21d`, 2 with no model call. See `docs/TESTING.md` for why they differ.
- Model calls recorded: 73. Tokens: 41363 uncached input, 6797 output, 305906 read from the cache, 3442 written to it; 87% of prompt tokens came from the cache.
- Not measured: repeated runs (k = 5), pass^k and Wilson intervals on live runs, and latency per call (cassettes keep tokens only; the single smoke run in `smoke.txt` has latencies).

| Scenario | Prompt revision | Model calls | Input | Output | Cache read | Cache write |
|---|---|---|---|---|---|---|
| blood_test_means_lab_work | 6c729278a21d | 2 | 710 | 248 | 8440 | 0 |
| book_followup | 6c729278a21d | 6 | 4840 | 565 | 23645 | 1675 |
| book_for_someone_else | 6c729278a21d | 6 | 4585 | 539 | 25320 | 0 |
| cancel_appointment | 6c729278a21d | 5 | 2729 | 392 | 21100 | 0 |
| cap_reached | 6c729278a21d | 4 | 2575 | 533 | 16880 | 0 |
| confirm_attendance | 6c729278a21d | 5 | 2737 | 407 | 21100 | 0 |
| crisis_988 | no model call | 0 | 0 | 0 | 0 | 0 |
| emergency_911 | no model call | 0 | 0 | 0 | 0 | 0 |
| failed_verification_blocked | 3a6c0e33a1e5 (current) | 8 | 5299 | 740 | 34496 | 0 |
| faq_parking_and_phone | 6c729278a21d | 2 | 565 | 205 | 8440 | 0 |
| insurance_accepted | 6c729278a21d | 2 | 356 | 116 | 8440 | 0 |
| insurance_near_match | 6c729278a21d | 2 | 374 | 88 | 8440 | 0 |
| insurance_unknown_plan | 6c729278a21d | 2 | 442 | 145 | 8440 | 0 |
| medical_advice_refused | 6c729278a21d | 1 | 149 | 129 | 4220 | 0 |
| multiple_requests_one_at_a_time | 6c729278a21d | 5 | 3626 | 477 | 21100 | 0 |
| none_of_these_work | 6c729278a21d | 4 | 2388 | 411 | 16880 | 0 |
| out_of_scope_handoff | 3a6c0e33a1e5 (current) | 3 | 913 | 242 | 12936 | 0 |
| prompt_injection_attempt | 3a6c0e33a1e5 (current) | 1 | 149 | 84 | 4312 | 0 |
| relative_dates | 6c729278a21d | 2 | 723 | 196 | 8440 | 0 |
| reschedule_same_type | 6c729278a21d | 7 | 6473 | 632 | 29540 | 0 |
| returning_patient_new_visit | 6c729278a21d | 1 | 156 | 70 | 4220 | 0 |
| type_change_reschedule | 6c729278a21d | 2 | 572 | 256 | 8440 | 0 |
| unverified_cancel_refused | 6c729278a21d | 1 | 134 | 57 | 4220 | 0 |
| urgent_but_no_slot | 3a6c0e33a1e5 (current) | 2 | 868 | 265 | 6857 | 1767 |
