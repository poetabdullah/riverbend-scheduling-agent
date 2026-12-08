# Handoff: starting Part 2 from the Part 1 submission

Part 1 is the commit tagged `part-1-submission` (`git show part-1-submission`). Never move or delete that tag, and never rewrite history before it. Part 2 (voice) continues on `main` with the next work number after the highest `[NNN]` in `git log main`.

Read first: `CLAUDE.md` (loads itself), `docs/REQUIREMENTS.md` (the spec), then the section you need in `docs/ARCHITECTURE.md`. This file does not repeat them.

## Architecture in 10 lines
1. Calls go one way: interface (CLI now, voice later) -> agent core -> `ApiClient` (httpx2) -> API -> domain.
2. `domain/` is pure: types, slot grid, hours and DST, capacity, lifecycle, verification, `is_explicit_affirmation`.
3. `api/` (FastAPI) enforces every rule and owns the transaction; `storage/` is SQLite behind a repository interface with Alembic.
4. `data/seed.json` holds the clinic facts. It is read-only: load it, never copy its values.
5. `agent/orchestrator.py` runs the loop: safety check first, then the model, then tools, with a bounded history.
6. Ten intent-level tools with strict schemas live in `agent/tools.py`; dispatch is an explicit registry.
7. State changes are prepare then commit. Code checks the pending id, the payload hash and the patient's next turn.
8. Which-appointment (R-22) is enforced in `agent/choice.py`, not in the prompt.
9. The prompt `prompts/system_v1.md` and the tool list are static and cached; per-turn state goes last.
10. `evals/` replays recorded model replies (cassettes) against the real agent, API and rules.

## Where things live
- Run: `make chat` (needs `ANTHROPIC_API_KEY` in `.env`), `make run-api`, `make demo` (offline replay of all scenarios), `make demo-api`.
- Test: `make ci` is the definition of passing; `make test-fast` while iterating. Layers and gates: `docs/TESTING.md`.
- Manual API walkthrough: `docs/DEMO.md`. Routes and errors: `docs/API.md`.
- Config: `src/riverbend/config.py` is the only `.env` loader; names are in `.env.example`.
- Evidence: `tests/evals/cassettes/`, `transcripts/`, `test-results/`, `ai-threads/` (redacted session exports).

## Voice entry points (what Part 2 plugs into)
- The core takes text and returns text. A voice server runs one `Agent` per call, in a worker thread around the blocking `handle`.
- `Agent.interrupt()` drops an unsent pending action when the caller talks over a read-back (R-143).
- Speaking the confirmation code letter by letter belongs to the voice layer, not the agent text.
- Latency budget, holding phrases and misheard-input recovery are open: see "Known limits for voice" in `docs/ARCHITECTURE.md`.
- A new interface sits beside `src/riverbend/cli.py` and must not import from it.

## Open limitations (full list: `docs/ARCHITECTURE.md`, "Known limitations")
- No live pass^k was run; one live pass at k=1 passed 24 of 24.
- 18 of 22 model-backed cassettes were recorded under the previous prompt revision, guarded by `ALLOWED_PREVIOUS_PROMPT.json`.
- R-22 has never been seen with the real model; it is covered by scripted-model tests only.
- Verification limits are speed bumps, since the caller chooses the session id (A-28). The booking route reveals a full per-patient cap (A-19).
- Mutation testing ran once: 88.1% killed, 93 survivors untriaged (`test-results/mutation.txt`).

## Lessons learned
- **Live model calls need the user's word.** The API credit ran out in Part 1 and the user ruled out further calls. Targets `smoke-live`, `record-cassettes`, `evals-live` and `live-all` run only when the user asks in that message; they run them or approve the prompt.
- **Never read, print or log the key or `.env`.** Debugging needs a failure message that names the variable and the cause, never the value.
- **A duplicate `ANTHROPIC_API_KEY` line hid the real key.** The later, empty line won, and `python-dotenv` never overrides a set variable, even an empty one. `load_env` now fills unset or empty names only.
- **A key copied one character short gives a 401.** Check length and prefix without printing the value.
- **Cassettes are tied to the prompt and tool hashes (R-150).** Any edit to `system_v1.md` or a tool definition fails the suite until the affected scenarios are re-recorded, which costs credits. Ask before editing either.
- **Never weaken a test to make it pass.** A failing scenario means fixing the agent, prompt or tools.
- **Never poll CI.** Open the PR, give the link and stop; the user checks it and merges.
- **The user merges.** Never merge, push to `main` or use `--no-verify`. Reviews stay local and never go to GitHub.
- **Check a reviewer's finding before acting on it.** Several were wrong or already handled; several caught real bugs. Verify each against the code.
- **A doc claim must be checkable against code or test output.** The Part 1 audit found "guaranteed", "exactly what CI runs" and a wrong call count. Word claims at what the code enforces.
- **Gates must cover everything that ships.** `scripts/` shipped an infinite recursion because it had no tests. Every directory with logic is under ruff, mypy and tests.
- **Parallel evals exposed shared global state** (Alembic, Pydantic). Add a regression test for each such race.
- **Generated files can be reverted by accident.** `git checkout -- test-results` discards a hand edit; `test-results/live/smoke.txt` is restored by hand from the one live run and says so.
- **The repo is public.** Only the redacted `ai-threads/` exports may hold personal names or paths. `tests/unit/test_ai_threads.py` guards them from the gitignored `.local/forbidden-terms.txt`.
- **Report format:** decisions first (numbered), then at most 5 change bullets, then a status line with the run URL.
- **`mutmut` runs on Python 3.14 only** and needs a Rust compiler on an Intel Mac (A-31).
