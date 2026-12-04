# Riverbend Scheduling Agent

[![CI](https://github.com/poetabdullah/riverbend-scheduling-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/poetabdullah/riverbend-scheduling-agent/actions/workflows/ci.yml)

A patient-facing text assistant for Riverbend General Hospital (fictional) that books, cancels, reschedules and confirms appointments and answers insurance and FAQ questions, backed by a mock scheduling API. Part 2 adds voice to the same agent.

Behaviour is specified in [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md); decisions and reasoning are in [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md).

## Prerequisites
- Python 3.15, with 3.14 also supported (pinned in `.python-version`)
- [uv](https://docs.astral.sh/uv/)
- An Anthropic API key (only to chat with the real model; tests need none)

## Setup
```bash
make setup            # installs dependencies and the git hooks
cp .env.example .env  # then fill in ANTHROPIC_API_KEY and RIVERBEND_MODEL
make ci               # lint, types, tests with coverage, build smoke test
```

## Run
TODO: one command to start the CLI chat (added with the CLI).

## Test
`make ci` is exactly what GitHub runs. Layers, hooks and how to add tests: [docs/TESTING.md](docs/TESTING.md). Tests are offline and need no API key.

### Regenerate `test-results/`
`make test` (or `make ci`) rewrites `test-results/junit.xml`, `coverage.xml` and `coverage-summary.txt`. Commit the folder after regenerating. CI uploads it as an artifact and never commits.

### Live evals (optional, uses your API key and costs money)
`make evals-live`, or the manually triggered "Live evals" workflow.

## Environment variables
See [.env.example](.env.example). No real keys are committed.

## Documentation
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): components and design decisions
- [docs/API.md](docs/API.md): routes, errors, time format
- [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md), [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md)
- `transcripts/`: sample conversations from real runs (TODO)
