---
name: verify
description: Run the full definition of done for this repo: format check, lint, strict type-check, tests with coverage, then summarise. Use before committing or when asked if the work is done.
allowed-tools: Bash(make *), Bash(uv run *)
---
Run `make ci` from the repo root. It runs, in order: format check, ruff lint, strict mypy, pytest with JUnit XML and coverage into `test-results/`.

- On failure, stop at the first failing step and report its output. Do not fix by weakening rules, deleting tests or adding ignores.
- On success, report: steps passed, test count, total coverage from `test-results/coverage-summary.txt`, and any warnings.
- Then list REQUIREMENTS rows touched in this change whose Enforced in or Test column is still TBD.

"Done" means this skill is green. Do not run live evals here.
