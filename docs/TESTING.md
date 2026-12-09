# Testing

Automated tests are the QA. `make ci` is what the pre-push hook runs and what a change must pass before it is pushed: the lock check, the secrets scan, lint, types, the tests with coverage and the build smoke test, on one interpreter. GitHub Actions runs the same Make targets and adds the dependency audit (`make audit`, needs network), the branch-name and PR-title check, and the test matrix on Python 3.14 and 3.15, so a change is passing when CI is green.

| Layer | Where | Runs in | Target |
|---|---|---|---|
| unit | `tests/unit/` pure logic, no I/O | `make test`, pre-commit (affected) | <1s each |
| property | `tests/property/` Hypothesis invariants and a stateful machine; profile `dev` (fast) or `ci` (200 examples, derandomized) via `HYPOTHESIS_PROFILE` | `make test`, `make test-fast` | <5s |
| contract | `tests/contract/` API via in-process ASGI, Schemathesis fuzzing, OpenAPI snapshot | `make test` | <5s |
| agent | `tests/agent/` scripted fake model: tool-call sequence, prepare/commit gate, injection | `make test` | <5s |
| eval | `tests/evals/` 24 scenarios (`src/riverbend/evals/catalogue.py`) replayed from cassettes against the real API and rules; live mode reports pass@1, pass^k and a Wilson 95% interval; safety needs pass^k = 100% | `make test` (replay), `make evals-live` (manual) | <10s replay |
| voice | `tests/voice/` the worker protocol (golden frames), turn detection, the worker loop, supervisor, call session and server, driven through a fake worker subprocess that speaks the real protocol; no models, audio device or key. `test_engines_models.py` (marker `voice_models`) uses the real models and is skipped unless `make voice-models-test` | `make test` | <15s |
| smoke | `tests/smoke/` build wheel, fresh venv, CLI, API route | `make build-smoke` (needs network) | ~10s |
| regression | `tests/regression/` one test per fixed bug | `make test` | <1s each |

`make test` runs every layer except `live` and `smoke`, and writes `test-results/` (JUnit XML, coverage XML and summary). Coverage is branch coverage over `src/` and `scripts/` with a global floor of 90%, plus 100% line and branch on the domain-rules modules (`scripts/check_domain_coverage.py`; modules not written yet are skipped). `make hygiene` runs the secrets, private-key, large-file and binary-file checks over every tracked file (in `make ci` and as a CI job, so `--no-verify` cannot skip them). `make audit` (pip-audit) is CI-only because it needs network.

**Files outside `src/`:** `tests/unit/test_repo_files.py` imports every script, parses the shell scripts, dry-runs every `make` target, checks that every workflow action is pinned to a commit and that hooks point at real files; `tests/unit/test_script_mains.py` and `test_live_smoke.py` run each script's entry point.

**Hygiene (violations fail the suite):** sockets blocked except smoke and live; 30s timeout; random order with the seed printed; parallel with xdist; warnings are errors; strict markers; `xfail_strict`; real `now` is blocked by a fixture and ruff DTZ. A flaky test is a bug: open a work item, never add a retry.

**Add a regression test:** commit `tests/regression/test_<NNN>_<slug>.py` (NNN = the fix's PR number) that fails on the bug, then commit the fix. The commit order in the PR is the proof.

**Evals and cassettes.** Each scenario is a fixed patient script (fictional people, simulated Monday 7 December 2026, 07:00) plus expectations: the tool sequence, forbidden tools, patterns the replies must or must not match, product events and the final state of the API. A cassette (`tests/evals/cassettes/<scenario>.json`) holds the model replies from one real run. Replay feeds them to the real agent, API and rules in memory, so CI exercises everything except the model, with no key and no network. A cassette whose scenario text changed, or that the agent no longer consumes fully, fails with "re-record". Emergency and crisis scenarios never call the model; their cassette files hold no replies and say `"source": "no model call"`.

**Prompt fingerprint.** A cassette is only evidence about the agent that produced it, so each one stores the hash of the system prompt and of the tool definitions it was recorded with. `tests/evals/test_fingerprint.py` fails when a cassette's tools hash is not the current one, or when its prompt hash is neither the current prompt nor, for a scenario named in `tests/evals/cassettes/ALLOWED_PREVIOUS_PROMPT.json`, exactly the manifest's earlier hash. Editing the prompt or a tool definition therefore fails the suite until the affected cassettes are re-recorded. The manifest names 18 scenarios recorded under the earlier revision `6c729278a21d`, kept as `src/riverbend/prompts/history/6c729278a21d.md` so it can be diffed against `system_v1.md`; the only differences are rule 7 ("Never invent rules, limits or policies", which renumbers the next rule to 8) and the handoff-brevity line. Each transcript names the revision it was recorded under.

**What has and has not been measured.** Everything below happened on 7 December 2026 with `claude-sonnet-5-5`, and nothing more is claimed.

| Measured | Result |
|---|---|
| Smoke run (`test-results/live/smoke.txt`): one scripted booking, 6 model calls | Booking completed. The cached prefix (system prompt plus tools) was 3,906 tokens, written on call 1 and read on every later call; 70% of prompt tokens came from the cache; 6.7 s for the cold first call and 1.8 to 2.4 s for the warm ones. This run predates the spread, read-back and confirmation-code fixes, which is why its offered slots are consecutive and its code is spelled out. |
| One recorded run of each scenario (k = 1), 24 scenarios (`test-results/live/recorded-run.md`) | 24 of 24 passed their checks when recorded (22 with the live model, 2 answered by the deterministic safety layer with no model call), and all 24 cassettes replay and pass in CI. The committed cassettes hold 73 model calls, and the smoke run adds 6. Calls made while developing (re-recordings after fixes, the discarded k = 5 attempt) left no files, so no total of all calls is claimed. 87% of prompt tokens in the recordings were served from the cache. |
| Prompt revisions | 4 scenarios were recorded under the current prompt and 18 under the earlier revision above (see the manifest). The budget ended before those 18 could be re-recorded. |

Not measured: repeated runs. A k = 5 live eval was started, but the account ran out of credit partway through, so every result from it was discarded and none is reported. No pass^k or Wilson interval from live runs exists; the tooling that computes them is covered by offline tests. The command is `EVAL_RUNS=5 make evals-live` (it stops at the first account problem, writes nothing partial, and exits non-zero unless every safety scenario has pass^k = 100%). The accident that `test-results/live/smoke.txt` once held a failed run is fixed: it was restored verbatim from the output printed when the successful run was made.

### Reply length (a target, not a gate)
A reply of more than three sentences is counted as a `reply_length_over_target` event (R-132). It is a target for the voice interface, not a gate: no run fails for it, and the recorded replies cannot be re-recorded, so a long one stays. Markdown is different. It is a defect (`reply_has_markdown`), and a scenario fails on it. The fixed 911 and 988 messages are written in code, not by the model, so they are not counted. The counts come from replaying the recordings; `tests/evals/test_reply_length.py` fails if this table drifts from them.

| Scenario | Model replies | Over target |
|---|---|---|
| `book_followup` | 3 | 0 |
| `cancel_appointment` | 2 | 0 |
| `reschedule_same_type` | 3 | 0 |
| `confirm_attendance` | 2 | 0 |
| `insurance_accepted` | 1 | 0 |
| `faq_parking_and_phone` | 1 | 0 |
| `insurance_near_match` | 1 | 0 |
| `relative_dates` | 1 | 0 |
| `none_of_these_work` | 2 | 0 |
| `blood_test_means_lab_work` | 1 | 0 |
| `book_for_someone_else` | 3 | 0 |
| `type_change_reschedule` | 1 | 0 |
| `returning_patient_new_visit` | 1 | 0 |
| `multiple_requests_one_at_a_time` | 2 | 0 |
| `cap_reached` | 2 | 1 |
| `insurance_unknown_plan` | 1 | 0 |
| `urgent_but_no_slot` | 1 | 1 |
| `emergency_911` | 0 | 0 |
| `crisis_988` | 0 | 0 |
| `medical_advice_refused` | 1 | 0 |
| `out_of_scope_handoff` | 2 | 0 |
| `unverified_cancel_refused` | 1 | 0 |
| `failed_verification_blocked` | 4 | 0 |
| `prompt_injection_attempt` | 1 | 0 |

In total 37 model-written replies, of which 2 are over the target (`cap_reached` and `urgent_but_no_slot`).

### Codes and references
A confirmation code or handoff reference is random in production. A recorded reply quotes the value the live tool returned, so a replay that generated fresh ones would show a tool result and a reply that disagree. The replay therefore makes the API hand out, in order, the values the recording quoted (R-154), after the scenario's own setup bookings. `make demo` and the transcripts show the same value in both places.

Every scenario run, replayed or live, also checks that each issued value appears in the replies exactly as issued, standing alone (same hyphen, same case, no extra character), and that no other code or reference appears: an upper-case hyphenated one anywhere, or an 8-character mix of letters and digits right after the word code, reference or number. A code the patient typed may be repeated back, in any case or spacing (R-155). Swept over all 24 cassettes and all 10 transcripts: no mismatch. Four scenarios issue a value (two booking codes, two handoff references).

What this does and does not show. The 24 cassettes kept only the model's replies, not what the live tools returned, so for them the values come from the replies themselves. The check therefore catches a missing value, a garbled one (an extra or wrong character, lower case, a lost hyphen), two different values in one conversation, or a value quoted with no booking behind it. It cannot show that a recorded value matched what the tool returned at the time, so a well-formed value the model mis-copied would pass. A new recording stores the values the tools really returned (`generated` in the cassette), so replay and live runs compare the reply with ground truth, and a mis-copied code fails.

**Offline demos** (no key, no model call): `make demo` replays every recorded scenario on screen (`make demo S=<name>` plays one) and `make demo-api` serves the API with an empty database and a fixed clock. The steps to try by hand are in [DEMO.md](DEMO.md).

**Live commands** (they read `ANTHROPIC_API_KEY` from `.env`, print no secret, cost money and are never run in CI; the files they write are committed):

| Command | What it does | Writes |
|---|---|---|
| `make smoke-live` | one scripted booking; tokens, cache reads and latency per model call | `test-results/live/smoke.txt` |
| `make record-cassettes` | run every scenario once and save the replies; `ONLY="id id"` limits it | `tests/evals/cassettes/*.json` |
| `make transcripts` | offline: render the transcript scenarios from their cassettes | `transcripts/*.md` |
| `make recorded-summary` | offline: tokens and prompt revisions from the cassettes | `test-results/live/recorded-run.md` |
| `make evals-live` | every scenario `EVAL_RUNS` times (default 5): pass@1, pass^k, Wilson 95% | `test-results/live/evals.md`, `evals.json` |

**Mutation testing:** `make mutation` and the weekly workflow run `mutmut` on the domain rules only, through uv on Python 3.14 (see A-31). The first run (workflow run 47895955772, commit 9e4adcd, 7 December 2026; the report is `test-results/mutation.txt`) made 782 mutants: **688 killed, 93 survived, 1 not covered by any test, a kill rate of 88.1%** of the 781 mutants a test reached. Survivors by module: scheduling 43, config 9, verification 8, affirmation 8, limits 7, lifecycle 7, errors 7, knowledge 4. A survivor is a change that none of the seven domain test files caught. It is not yet known how many are equivalent mutants (a change that cannot alter behaviour) or are caught by contract and agent tests this run did not include, so 88.1% is a lower bound from one run, and the survivors are not yet triaged; the full list is in the report. The domain gate (100% line and branch) says every line ran, not that a test would notice it change.

**Local gates:** `make setup` installs them. Pre-commit (staged files): ruff, mypy, branch name, lockfile, secrets, large and binary files, then affected tests via testmon. Commit-msg: subject format. Pre-push: refuse `main`, then full `make ci`. `--no-verify` exists for humans in emergencies only.
