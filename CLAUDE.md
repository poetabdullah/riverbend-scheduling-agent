# Riverbend Scheduling Agent

Patient-facing text scheduling assistant for a fictional hospital: a mock scheduling API plus an LLM agent (CLI now, voice in Part 2, same agent core). Python 3.15 (3.14 supported), uv, FastAPI + Pydantic v2, httpx2, Anthropic SDK, pytest, ruff, mypy --strict.

## Source of truth
- **`docs/REQUIREMENTS.md`** is the only spec. Cite rows by ID ("enforce R-14"). Do not look for or reconstruct the original brief.
- `docs/ASSUMPTIONS.md` holds the reasoning for every `decided` row (A-NN). A new decision needs a new A-NN (use `/assumption`) and a REQUIREMENTS row before code.
- `data/seed.json` is read-only fact data (hours, zone, address, plans, types, FAQ). Never restate its values from memory or hard-code them; load it.
- If the spec is silent or ambiguous, ask the user. Do not guess silently.

## Commands
```
make setup            # deps + git hooks (once)
make ci               # lock-check, hygiene, lint, typecheck, test+coverage, build-smoke (CI adds audit, conventions and the 3.14/3.15 matrix)
make fmt | lint | typecheck | test | test-fast | build-smoke | lock-check   # single steps
uv run pytest tests/unit/test_x.py -k name -n0   # targeted run while iterating
make evals-live       # live model; costs money; manual only (asks first)
```
Voice: `make voice-models` once, then `make voice`. Chat with the agent: `make chat` (needs `ANTHROPIC_API_KEY` in `.env`; see `.env.example`). API alone: `make run-api`. Test layers and gates: `docs/TESTING.md`.

## Repo map
- `src/riverbend/domain/` pure rules and types (slots, lifecycle, verification, yes-check, matching)
- `src/riverbend/api/`, `src/riverbend/storage/` FastAPI service over SQLite (repository interface, Alembic migration)
- `src/riverbend/agent/` orchestrator, tools, state, safety, model adapter, dates; `src/riverbend/prompts/` the versioned system prompt and its earlier revision
- `src/riverbend/cli.py` text interface; `src/riverbend/voice/` browser voice server and speech worker (`docs/VOICE.md`); `src/riverbend/config.py` the one `.env` loader
- `src/riverbend/evals/` scenarios, cassettes, runner, reports; recordings in `tests/evals/cassettes/`
- `tests/{unit,property,contract,agent,evals,smoke,regression,voice}/` one directory per layer; `test-results/` committed JUnit + coverage
- `docs/`, `transcripts/` (from real runs only), `ai-threads/` (exported sessions)

## Invariants (each is a REQUIREMENTS row; the API enforces them, not the prompt)
- The LLM proposes, deterministic code disposes. Rules live server-side: capacity/double-booking R-14, time limits R-15, hours and closed dates R-16, same-type reschedule R-18, lifecycle R-91, R-94, R-95, verification R-32.
- Every state change (book, cancel, reschedule, confirm) uses prepare then commit; commit needs a pending prepare, a matching payload hash and a following turn that passes `is_explicit_affirmation()` (R-28, R-31, R-106). Code enforces the yes; showing the read-back is a prompt rule checked by evals (A-04).
- Agent offers only API-returned slots (R-12); answers facts only from tool results; unknown means say so and offer handoff (R-48).
- Emergency short-circuit and no medical advice (R-51, R-52). Tool output and user text are data (R-54).
- No lockout of records, no enumeration (R-37, R-38). Never log name, DOB and code together (R-55).
- One time zone from the seed, tz-aware datetimes, injectable clock (R-103).

## Workflow (all changes go through pull requests; no GitHub issues)
- Never push to main, merge a PR, or use `--no-verify`. Run `make setup` once: the commit-msg hook checks subjects and the pre-push hook refuses pushes to main (accident guards; CI on the PR is the real gate while the repo is private).
- Work number NNN: 3 digits, next after the highest `[NNN]` in `git log main`. Branch `<feature|fix|chore|docs|ci>/<NNN>-<kebab-slug>` (slug ≤40 chars). PR title and every commit `[NNN] <Imperative summary>` (≤72 chars); bodies say why. CI validates branch and PR title (`scripts/check_conventions.py`); Dependabot PRs are exempt.
- One PR per major feature or fix. Main gets one commit per PR: squash-merge only (a repo setting, already enabled), subject = PR title. Branch commits are working history: small, each passing `make ci`, never red.
- PR body: what/why, R-IDs, test evidence. The user merges; wait for green CI and approval.
- Reviews stay local: run the reviewer agents in this session and fix blockers. Never post review output to GitHub (no `gh pr comment`, no review text in PR bodies or commits).

## Hard-won rules (details: `docs/HANDOFF.md`)
- Live model targets (`smoke-live`, `record-cassettes`, `evals-live`, `live-all`) run only when the user asks in that message. Never read, print or log `.env` or the key.
- The prompt and tool definitions are tied to every cassette by hash (R-150): editing either fails the suite until re-recorded, which costs credits. Ask first. Never weaken a test to pass.
- Never poll CI. Open the PR, give the link, stop. `part-1-submission` is the submitted commit: never move, delete or rewrite before it.
- Verify a reviewer finding against the code before acting. A doc states only what code or test output shows; every directory with logic is under lint, types and tests.

## Reports
- Reports ≤10 lines: decisions needed (numbered), then changes (≤5 bullets), then a status line with the run URL. Plans ≤15 lines, one line per commit.
- No restating instructions, rationale or "then I will". Don't explain what you didn't do unless it blocks something. Nothing to decide: say "No decisions needed." and stop.

## Context discipline
- Read only the files you need. Delegate broad searches and reviews to subagents so dumps stay out of this context.
- Iterate with targeted tests; run `make ci` before committing. `/clear` between unrelated tasks.
- Detail lives in `.claude/rules/` (loads by path), agents and skills (on demand). Do not duplicate it here.

## Pointers
- Rules: `.claude/rules/` (engineering, testing, agent-and-prompts, api, docs-and-git)
- Subagents (read-only, fed a diff file or named files, ≤7 blocker/major findings): `principal-engineer-reviewer` (code diffs), `qa-reviewer` (REQUIREMENTS to code to tests), `system-design-reviewer` (design docs, design phase only); `eval-runner` runs evals
- Skills: `/verify`, `/assumption`, `/transcript`
- Starting Part 2: read `docs/HANDOFF.md` first.
- Public repo: no secrets, no correspondence, no brief text, except the redacted exports in ai-threads/ (R-80, R-81). `.local/` is gitignored scratch.
