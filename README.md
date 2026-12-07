# Riverbend Scheduling Agent

[![CI](https://github.com/poetabdullah/riverbend-scheduling-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/poetabdullah/riverbend-scheduling-agent/actions/workflows/ci.yml)

A patient-facing text assistant for Riverbend General Hospital (fictional). It books, cancels, reschedules and confirms appointments, and answers insurance and FAQ questions from the clinic's own data. It talks to a mock scheduling API that enforces every business rule, so the model can be wrong without a wrong booking being possible. Part 2 adds voice to the same agent core.

- **Behaviour** is specified in [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) (one testable row per rule, each linked to the code and test that enforce it); decisions and reasoning are in [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md).
- **Design** is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), the API in [docs/API.md](docs/API.md).
- **Sample conversations** from real runs of the agent are in [transcripts/](transcripts/).

## Prerequisites
- Python 3.15 (3.14 also works; the version is pinned in `.python-version`)
- [uv](https://docs.astral.sh/uv/) 0.13.12 (pinned in `pyproject.toml`; `uv` tells you if yours differs)
- `make` and `git`
- An Anthropic API key, only to chat with the real model. Every test runs offline and needs none.

## Setup
```bash
make setup            # installs dependencies and the git hooks
cp .env.example .env  # then set ANTHROPIC_API_KEY (and optionally RIVERBEND_MODEL)
```

## Run
```bash
make chat             # talk to the agent in your terminal; "quit" ends the conversation
```
`make chat` starts the mock API inside the same process, so there is nothing else to launch. The first run creates `data/riverbend.db` (SQLite, gitignored). To run the API on its own, or point the chat at it:
```bash
make run-api                              # http://127.0.0.1:8000, docs at /docs
uv run riverbend --api-url http://127.0.0.1:8000
```
Without a key, `make chat` says why (no `.env`, empty key, misnamed variable) and exits without calling anything.

## Demo (no key, no credits)
```bash
make demo             # replays every recorded conversation on screen; Enter for the next one
make demo S=cancel_appointment   # one scenario
make demo-api         # the real API on http://127.0.0.1:8000/docs with an empty database and a fixed clock
```
`make demo` uses the real agent, API and rules with the recorded model replies, so it needs no model call. `make demo-api` resets its database on every start; [docs/DEMO.md](docs/DEMO.md) lists eleven steps to try by hand on the docs page, each with the expected result.

## Test
```bash
make ci               # exactly what GitHub runs: lock check, secrets scan, lint, types, tests with coverage, build smoke test
make test             # just the tests (about 30 seconds); writes test-results/
```
The suite is offline: hundreds of tests across unit, property (Hypothesis), contract (the API through its real HTTP layer, plus schema fuzzing), agent (a scripted model), eval (24 conversation scenarios replayed from recorded model replies) and regression layers. Layers, hooks and how to add a test: [docs/TESTING.md](docs/TESTING.md).

### Regenerate `test-results/`
`make test` (or `make ci`) rewrites `test-results/junit.xml`, `coverage.xml` and `coverage-summary.txt`. Commit the folder after regenerating. CI uploads it as an artifact and never commits.

## Environment variables
Copy `.env.example` to `.env`; the file is read only by the command-line entry points, never committed, and a real value in your shell always wins over it.

| Variable | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | none | Needed only to talk to the real model |
| `RIVERBEND_MODEL` | `claude-sonnet-5-5` | Model id (`--model` overrides it) |
| `RIVERBEND_DB_PATH` | `data/riverbend.db` | SQLite file for the mock API |
| `RIVERBEND_SEED_PATH` | `data/seed.json` | The clinic's facts (hours, plans, types, FAQ) |
| `SLOT_CAPACITY` | `1` | Appointments allowed at once (the seed has no providers) |
| `MIN_NOTICE_MINUTES` | `60` | No booking starts sooner than this |
| `BOOKING_WINDOW_DAYS` | `60` | No booking starts further ahead than this |
| `MAX_UPCOMING_PER_PATIENT` | `3` | Anti-hoarding cap per patient |
| `MAX_BOOKINGS_PER_SESSION` | `2` | Anti-hoarding cap per conversation |
| `GRANT_TTL_MINUTES` | `15` | How long a verification stays valid |
| `SESSION_ATTEMPT_LIMIT` | `3` | Failed verifications before a session is refused |
| `GLOBAL_FAILURES_PER_MINUTE` | `10` | Failures per minute before verification is slowed for everyone |
| `EVAL_RUNS` | `5` | Repeats per scenario in the live evals (see docs/TESTING.md) |

## How it is checked
The model proposes; deterministic code disposes. Booking, cancelling, rescheduling and confirming each take two steps (prepare, then commit), and the commit is refused in code unless the patient's next message is a clear yes. Emergencies and self-harm wording get 911 and 988 before the model sees the message. The API refuses double-booking, past or out-of-hours slots, type changes on reschedule and unverified changes whatever the agent says.

Conversation behaviour is tested with **cassettes**: the model replies from one real run of each scenario, replayed against the real agent, API and rules in CI. Each cassette stores the hash of the prompt and tools it was recorded with, so editing the tools, or the prompt, fails the suite; the guard is partial, because 18 cassettes were recorded one prompt revision before the final edit and an explicit manifest allows exactly that revision (see docs/TESTING.md). What was and was not measured live (one run of each scenario; no repeated-run statistics) is stated plainly in [docs/TESTING.md](docs/TESTING.md) and `test-results/live/`.

## Layout
| Path | What |
|---|---|
| `src/riverbend/domain/` | pure rules: slots, hours, DST, capacity, lifecycle, verification, yes-check, insurance matching |
| `src/riverbend/api/`, `src/riverbend/storage/` | FastAPI service over SQLite (SQLAlchemy, Alembic migration) |
| `src/riverbend/agent/` | orchestrator, tools, state, safety, model adapter, dates |
| `src/riverbend/prompts/` | the versioned system prompt (and its earlier revision) |
| `src/riverbend/evals/` | scenarios, cassettes, runner, reports |
| `src/riverbend/cli.py` | the terminal chat |
| `tests/` | one directory per test layer; `tests/evals/cassettes/` holds the recordings |
| `transcripts/` | readable conversations rendered from the recordings |
| `data/seed.json` | the clinic's facts, used as given |

## Documentation
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): components, tool design, risks and controls, trade-offs, what is out of scope
- [docs/API.md](docs/API.md): routes, errors, time format
- [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md), [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md), [docs/CLARIFICATIONS.md](docs/CLARIFICATIONS.md)
- [docs/DEMO.md](docs/DEMO.md): the offline demos and a manual API checklist
- [docs/TESTING.md](docs/TESTING.md): layers, cassettes, what has been measured
- [transcripts/](transcripts/): ten sample conversations
- [ai-threads/](ai-threads/): the AI sessions used to build this
