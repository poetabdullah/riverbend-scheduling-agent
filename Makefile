# `make ci` is the ONLY definition of "passing". GitHub Actions jobs and the pre-push hook call
# these same targets. All tools run through `uv run`, pinned in uv.lock.
.PHONY: voice voice-models voice-models-test voice-bench voice-transcripts voice-smoke demo demo-api record-cassettes transcripts recorded-summary live-all smoke-live chat run-api hygiene setup fmt lint format-check typecheck test test-fast build-smoke lock-check audit ci evals-live mutation

setup:  ## install dependencies and git hooks
	uv sync --locked
	uv run pre-commit install

fmt:  ## format and autofix
	uv run ruff format .
	uv run ruff check --fix .

format-check:
	uv run ruff format --check .

lint: format-check
	uv run ruff check .

typecheck:
	uv run mypy

# All layers except `live` and `smoke` (smoke has its own target). Writes test-results/.
test:
	mkdir -p test-results
	HYPOTHESIS_PROFILE=ci uv run pytest -m "not live and not smoke" \
	  --junitxml=test-results/junit.xml \
	  --cov --cov-report=xml:test-results/coverage.xml --cov-report=term
	sed -E -i.bak 's/ hostname="[^"]*"//' test-results/junit.xml && rm -f test-results/junit.xml.bak
	uv run coverage report > test-results/coverage-summary.txt
	uv run python scripts/check_domain_coverage.py test-results/coverage.xml

smoke-live:  ## one scripted booking against the real model; costs money; manual only
	uv run python scripts/live_smoke.py

chat:  ## talk to the scheduling agent in the terminal (needs ANTHROPIC_API_KEY in .env)
	uv run riverbend

voice-models:  ## download the speech models once (about 830 MB, each checked against a pinned SHA-256)
	uv run python scripts/fetch_voice_models.py

voice:  ## talk to the agent by voice in the browser (needs ANTHROPIC_API_KEY and `make voice-models`)
	uv run riverbend-voice

voice-models-test:  ## manual: the real speech models and the real worker process (needs `make voice-models`)
	RIVERBEND_VOICE_MODELS_TEST=1 uv run pytest tests/voice/test_engines_models.py -n0 -p no:randomly --timeout 180

voice-bench:  ## time the local speech engines on this machine (no model calls)
	uv run python scripts/voice_bench.py

voice-smoke:  ## one synthetic-audio turn through the real voice server and speech worker; no key, no microphone, no model call
	uv run python scripts/voice_smoke.py

voice-transcripts:  ## LIVE: record two voice calls into transcripts/voice (about 17 model calls, under $0.10); run only when asked
	uv run python scripts/voice_transcripts.py

run-api:  ## serve the mock API on http://127.0.0.1:8000
	uv run uvicorn riverbend.api.app:create_app --factory --port 8000

test-fast:  ## unit + property, dev Hypothesis profile
	HYPOTHESIS_PROFILE=dev uv run pytest -m "unit or property" -n0 -q

# Builds the wheel, installs it in a fresh venv, runs the CLI and the API. Needs network.
build-smoke:
	uv run pytest tests/smoke -m smoke -n0 -p no:randomly

lock-check:
	uv lock --check
	uv sync --locked

# CI-only (needs network for the vulnerability database); not part of `make ci`.
audit:
	@req=$$(mktemp) && trap 'rm -f $$req' EXIT && \
	uv export --locked --no-dev --no-emit-project --format requirements-txt -o $$req && \
	test -s $$req && \
	uv run pip-audit --requirement $$req --no-deps --disable-pip --progress-spinner off

# Secrets, private keys, large and binary files over every tracked file (also a CI job, so a
# commit made without the local hooks still gets scanned).
hygiene:
	uv run pre-commit run detect-secrets --all-files
	uv run pre-commit run private-keys --all-files
	uv run pre-commit run large-files --all-files
	uv run pre-commit run no-binary --all-files

# Cheapest first, same order as the CI jobs.
ci: lock-check hygiene lint typecheck test build-smoke

# Manual only: calls the real model and costs money. Set EVAL_RUNS for k.
record-cassettes:  ## live: run every scenario (or ONLY="id id") once and save the replies (costs money; manual)
	uv run python -m riverbend.evals record $(if $(ONLY),--only $(ONLY))

transcripts:  ## offline: render transcripts/ from the recorded cassettes
	uv run python -m riverbend.evals transcripts

demo:  ## offline, no credits: replay every recorded scenario in the terminal (S=<name> plays one)
	uv run python -m riverbend.evals demo $(if $(S),--only $(S))

demo-api:  ## offline: run the API with a fresh demo database; docs page at /docs (PORT=8000)
	uv run python -m riverbend.evals demo-api $(if $(PORT),--port $(PORT))

recorded-summary:  ## offline: write test-results/live/recorded-run.md from the cassettes
	uv run python -m riverbend.evals summary

evals-live:  ## live: every scenario k times (EVAL_RUNS, default 5); pass@1, pass^k, Wilson (costs money; manual)
	uv run python -m riverbend.evals live

live-all: smoke-live record-cassettes transcripts evals-live  ## everything live, in order; writes files, prints no secrets

# Manual or weekly: mutation testing on the domain-rules modules only; skips while none exist.
mutation:
	uv run python scripts/run_mutation.py
