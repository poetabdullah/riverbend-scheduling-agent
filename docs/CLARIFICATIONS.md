# Clarifications

Points the assignment left open, as they were settled before building. [REQUIREMENTS.md](REQUIREMENTS.md) cites them as `Clarification C-NN`. Each line is a neutral summary: where the assignment states a rule, the rule wins; where a clarification says "our call", the decision and its reasoning are in [ASSUMPTIONS.md](ASSUMPTIONS.md).

| ID | Clarification |
|---|---|
| C-01 | For a command-line tool, the exported conversation committed to `ai-threads/` is the shared AI thread, and its path goes in the submission. One export per session is fine. |
| C-02 | How the code is structured so Part 2 (voice) can reuse the agent is a design decision. |
| C-03 | A command-line chat is sufficient, and the README gives one command to run it. An HTTP endpoint or web UI is optional. |
| C-04 | No model provider is preferred or restricted. |
| C-05 | A mocked model in CI is fine. CI runs the full suite on every push without secrets. |
| C-06 | A confirmation code alone is sufficient verification; the alternative is name plus date of birth. Whether the code is tied to one appointment is our call, and it should reflect real-world practice. |
| C-07 | Limits on failed verification attempts, and whether to hide that a record exists, are our call. |
| C-08 | The assignment does not require verification or a read-back for confirming attendance; that is our call. |
| C-09 | A reschedule may use any open slot of the same type that the availability API returns, including the same day. The seed has no providers, and modelling them is optional. Keeping the original appointment until the new slot is secured is our call. |
| C-10 | The only stated scheduling rule is no double-booking. Anything beyond it (overlaps, the same type on the same day, several upcoming appointments) is our call. |
| C-11 | We design the availability API. The stated constraints are office hours in the hospital time zone, nothing in the past, no double-booking and the per-type durations. Slot interval, buffers, capacity and a booking window are our call. |
| C-12 | A simulated staff handoff is sufficient. |
| C-13 | Insurance answers come only from the accepted-plans list, with no guessing. How strictly to match is our call. |
| C-14 | No medical advice, and emergencies are told to call 911. Stopping the normal flow on an emergency is accepted. |
| C-15 | In-memory storage is fine; the seed data is loaded at startup and used as given. |
| C-16 | The time format is our call. All times are in the hospital time zone from the seed, and the format is documented in the API docs. |
| C-17 | JUnit XML and a coverage summary go in `test-results/`. The reviewer set no coverage threshold; the project chose its own (90% overall, 100% on the domain rules, in `pyproject.toml`). |
| C-18 | No language is preferred; Python is fine. |
