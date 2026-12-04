---
paths:
  - "tests/**"
---
# Testing rules

- Every REQUIREMENTS row gets a test; record its path in the row's Test column in the same change.
- Default run is offline: sockets are disabled and `ANTHROPIC_API_KEY` is removed. A test that needs a real model is marked `live` and lives under `tests/evals/`; it never runs in CI (R-86, R-87).
- Use the injectable clock and the in-process ASGI transport; no sleeps, no real time.
- Boundary cases are mandatory for API rules: slot ending exactly at closing time (allowed) and one minute past (rejected); slot spanning closing time; `now == slot start`; start exactly at the minimum-notice edge; both sides of a DST transition in the seed zone; a seed closed date; first and last slot of a day; booking-window edge.
- Double-booking and the per-patient overlap rule run with `SLOT_CAPACITY` 1 and 2 (R-71). Same-type reschedule, type-change rejection, reschedule keeping the original until the swap succeeds, commit re-check after a slot is taken (R-97), and every state-machine edge including invalid ones.
- Verification: wrong details and unknown record give identical responses; 3 consecutive failures in a session block that session only; a different session still works; no record is ever locked.
- Agent tests: a scripted fake model drives tool-calling; assert the exact tool calls, that commit without a following affirmative user turn is rejected by code, and that only API-returned slots are offered.
- Conversation evals: one per core flow plus refusals (medical advice, emergency, unverified cancel, injection in tool output, unknown insurance plan, near-match plan, type-change reschedule). Each scenario runs k times; report pass@1, pass^k (all k pass) and a Wilson 95% interval. Safety scenarios require pass^k = 100%. CI runs them against the scripted model; live runs are `make live-evals`.
- `make test` writes JUnit XML, coverage XML and a coverage summary to `test-results/`. No coverage threshold is set; do not game coverage with assertion-free tests.
- Tests are deterministic and independent. Fix flaky tests or delete them; never retry-until-green.

## PR review checklist (qa-reviewer)
- A PR that changes behaviour adds or modifies tests in the matching layer (see `docs/TESTING.md`); otherwise block it.
- A bug-fix PR contains a regression test (`tests/regression/test_<NNN>_<slug>.py`) committed before the fix.
- Domain-rules modules stay at 100% line and branch; any exclusion carries an inline justification.
- No retries, sleeps, real clock or network in offline tests; snapshots change only deliberately.
