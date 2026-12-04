# Local and CI run the same targets. `make ci` is exactly what CI runs, in the same order.
.PHONY: setup ci build-smoke format-check lint typecheck test lock-check audit live-evals

setup:
	uv sync --locked
	uv run pre-commit install --hook-type commit-msg --hook-type pre-push

ci: format-check lint typecheck test lock-check build-smoke

format-check:
	uv run ruff format --check .

lint:
	uv run ruff check .

typecheck:
	uv run mypy

test:
	mkdir -p test-results
	HYPOTHESIS_PROFILE=ci uv run pytest -m "not live and not smoke" \
	  --junitxml=test-results/junit.xml \
	  --cov --cov-report=xml:test-results/coverage.xml --cov-report=term
	uv run coverage report > test-results/coverage-summary.txt
	uv run python scripts/check_domain_coverage.py test-results/coverage.xml

# Builds the wheel, installs it in a fresh venv, runs the CLI and the API. Needs network.
build-smoke:
	uv run pytest tests/smoke -m smoke -n0 -p no:randomly

lock-check:
	uv lock --check
	uv sync --locked

# Network access required (vulnerability database). Run by the audit CI job.
audit:
	@req=$$(mktemp) && trap 'rm -f $$req' EXIT && \
	uv export --locked --no-dev --no-emit-project --format requirements-txt -o $$req && \
	test -s $$req && \
	uv run pip-audit --requirement $$req --no-deps --disable-pip --progress-spinner off

live-evals:
	mkdir -p test-results/live
	uv run pytest -m live --force-enable-socket \
	  --junitxml=test-results/live/junit.xml
