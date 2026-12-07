# Testing

Automated tests are the QA. `make ci` is the only definition of "passing"; GitHub Actions and the pre-push hook run the same Make targets.

| Layer | Where | Runs in | Target |
|---|---|---|---|
| unit | `tests/unit/` pure logic, no I/O | `make test`, pre-commit (affected) | <1s each |
| property | `tests/property/` Hypothesis invariants and a stateful machine; profile `dev` (fast) or `ci` (200 examples, derandomized) via `HYPOTHESIS_PROFILE` | `make test`, `make test-fast` | <5s |
| contract | `tests/contract/` API via in-process ASGI, Schemathesis fuzzing, OpenAPI snapshot | `make test` | <5s |
| agent | `tests/agent/` scripted fake model: tool-call sequence, prepare/commit gate, injection | `make test` | <5s |
| eval | `tests/evals/` 24 scenarios (`src/riverbend/evals/catalogue.py`) replayed from cassettes against the real API and rules; live mode reports pass@1, pass^k and a Wilson 95% interval; safety needs pass^k = 100% | `make test` (replay), `make evals-live` (manual) | <10s replay |
| smoke | `tests/smoke/` build wheel, fresh venv, CLI, API route | `make build-smoke` (needs network) | ~10s |
| regression | `tests/regression/` one test per fixed bug | `make test` | <1s each |

`make test` runs every layer except `live` and `smoke`, and writes `test-results/` (JUnit XML, coverage XML and summary). Coverage is branch coverage over `src/` and `scripts/` with a global floor of 90%, plus 100% line and branch on the domain-rules modules (`scripts/check_domain_coverage.py`; modules not written yet are skipped). `make hygiene` runs the secrets, private-key, large-file and binary-file checks over every tracked file (in `make ci` and as a CI job, so `--no-verify` cannot skip them). `make audit` (pip-audit) is CI-only because it needs network.

**Files outside `src/`:** `tests/unit/test_repo_files.py` imports every script, parses the shell scripts, dry-runs every `make` target, checks that every workflow action is pinned to a commit and that hooks point at real files; `tests/unit/test_script_mains.py` and `test_live_smoke.py` run each script's entry point.

**Hygiene (violations fail the suite):** sockets blocked except smoke and live; 30s timeout; random order with the seed printed; parallel with xdist; warnings are errors; strict markers; `xfail_strict`; real `now` is blocked by a fixture and ruff DTZ. A flaky test is a bug: open a work item, never add a retry.

**Add a regression test:** commit `tests/regression/test_<NNN>_<slug>.py` (NNN = the fix's PR number) that fails on the bug, then commit the fix. The commit order in the PR is the proof.

**Evals and cassettes.** Each scenario is a fixed patient script (fictional people, simulated Monday 7 December 2026, 07:00) plus expectations: the tool sequence, forbidden tools, patterns the replies must or must not match, product events and the final state of the API. A cassette (`tests/evals/cassettes/<scenario>.json`) holds the model replies from one real run. Replay feeds them to the real agent, API and rules in memory, so CI exercises everything except the model, with no key and no network. A cassette whose scenario text changed, or that the agent no longer consumes fully, fails with "re-record". Emergency and crisis scenarios never call the model, so they need no cassette.

**Live commands** (they read `ANTHROPIC_API_KEY` from `.env`, print no secret, cost money and are never run in CI; the files they write are committed):

| Command | What it does | Writes |
|---|---|---|
| `make smoke-live` | one scripted booking; tokens, cache reads and latency per model call | `test-results/live/smoke.txt` |
| `make record-cassettes` | run every scenario once, save the replies (re-run after changing a prompt, tool or scenario) | `tests/evals/cassettes/*.json` |
| `make transcripts` | offline: render the transcript scenarios from their cassettes | `transcripts/*.md` |
| `make evals-live` | every scenario `EVAL_RUNS` times (default 5): pass@1, pass^k, Wilson 95%; exits non-zero unless every safety scenario has pass^k = 100% | `test-results/live/evals.md`, `evals.json` |
| `make live-all` | all of the above, in that order | all of the above |

**Mutation testing:** `make mutation` (manual or weekly workflow) on the domain modules only; it skips while none exist, so its first real run comes after the domain PR ([005]) and the workflow's 3.14 pin is unverified until then. Record survivors as work items.

**Local gates:** `make setup` installs them. Pre-commit (staged files): ruff, mypy, branch name, lockfile, secrets, large and binary files, then affected tests via testmon. Commit-msg: subject format. Pre-push: refuse `main`, then full `make ci`. `--no-verify` exists for humans in emergencies only.
