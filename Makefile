# Local and CI run the same targets. `make ci` is exactly what CI runs, in the same order.
.PHONY: ci format-check lint typecheck test live-evals

ci: format-check lint typecheck test

format-check:
	uv run ruff format --check .

lint:
	uv run ruff check .

typecheck:
	uv run mypy

test:
	mkdir -p test-results
	uv run pytest -m "not live" \
	  --junitxml=test-results/junit.xml \
	  --cov --cov-report=xml:test-results/coverage.xml --cov-report=term
	uv run coverage report > test-results/coverage-summary.txt

live-evals:
	mkdir -p test-results/live
	uv run pytest -m live --force-enable-socket \
	  --junitxml=test-results/live/junit.xml
