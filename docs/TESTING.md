# Testing

Automated tests are the QA. `make ci` is the only definition of "passing"; GitHub Actions and the pre-push hook run the same Make targets.

| Layer | Where | Runs in | Target |
|---|---|---|---|
| unit | `tests/unit/` pure logic, no I/O | `make test`, pre-commit (affected) | <1s each |
| property | `tests/property/` Hypothesis invariants and a stateful machine; profile `dev` (fast) or `ci` (200 examples, derandomized) via `HYPOTHESIS_PROFILE` | `make test`, `make test-fast` | <5s |
| contract | `tests/contract/` API via in-process ASGI, Schemathesis fuzzing, OpenAPI snapshot | `make test` | <5s |
| agent | `tests/agent/` scripted fake model: tool-call sequence, prepare/commit gate, injection | `make test` | <5s |
| eval | `tests/evals/` scenarios replayed from cassettes; `live` mode reports pass@1, pass^k and a Wilson 95% interval; safety needs pass^k = 100% | `make test` (replay), `make evals-live` (manual) | <5s replay |
| smoke | `tests/smoke/` build wheel, fresh venv, CLI, API route | `make build-smoke` (needs network) | ~10s |
| regression | `tests/regression/` one test per fixed bug | `make test` | <1s each |

`make test` runs every layer except `live` and `smoke`, and writes `test-results/` (JUnit XML, coverage XML and summary). Coverage is branch coverage with a global floor of 90%, plus 100% line and branch on the domain-rules modules (`scripts/check_domain_coverage.py`; modules not written yet are skipped). `make hygiene` runs the secrets, private-key, large-file and binary-file checks over every tracked file (in `make ci` and as a CI job, so `--no-verify` cannot skip them). `make audit` (pip-audit) is CI-only because it needs network.

**Hygiene (violations fail the suite):** sockets blocked except smoke and live; 30s timeout; random order with the seed printed; parallel with xdist; warnings are errors; strict markers; `xfail_strict`; real `now` is blocked by a fixture and ruff DTZ. A flaky test is a bug: open a work item, never add a retry.

**Add a regression test:** commit `tests/regression/test_<NNN>_<slug>.py` (NNN = the fix's PR number) that fails on the bug, then commit the fix. The commit order in the PR is the proof.

**Re-record cassettes:** TODO until the recorder lands with the evals PR; cassettes live in `tests/evals/cassettes/`.

**Live evals:** `EVAL_RUNS=5 make evals-live` (sets `RIVERBEND_LIVE=1`; live tests skip without it), or the manual "Live evals" workflow. They cost money; never in CI.

**Mutation testing:** `make mutation` (manual or weekly workflow) on the domain modules only; it skips while none exist, so its first real run comes after the domain PR ([005]) and the workflow's 3.14 pin is unverified until then. Record survivors as work items.

**Local gates:** `make setup` installs them. Pre-commit (staged files): ruff, mypy, branch name, lockfile, secrets, large and binary files, then affected tests via testmon. Commit-msg: subject format. Pre-push: refuse `main`, then full `make ci`. `--no-verify` exists for humans in emergencies only.
