---
paths:
  - "src/**/*.py"
---
# Engineering rules (src/)

Review bar: a maintainer who rejects patches. Every rule below is checkable.

**Data first**
- Define domain types and state transitions in `domain/` before logic. Types are frozen Pydantic models or enums; no raw dicts crossing module boundaries.
- Appointment status transitions live in one function; invalid ones raise a typed error with a stable code (R-91, R-94, R-95).

**Rules are enforced server-side**
- Business rules live in domain/API code, never only in a prompt (see CLAUDE.md invariants). A rule without a REQUIREMENTS row does not get coded; add the row first.
- Read the seed once at startup into typed config; never hard-code seed values (R-56).

**Time**
- One module owns the hospital time zone (loaded from the seed). Datetimes are tz-aware everywhere; naive datetimes are a bug. ISO-8601 with offset at every boundary (R-103).
- Never call `datetime.now()` or `time.time()` outside the clock module; take a `Clock` parameter (R-103).

**Errors and validation**
- One exception hierarchy with a stable string `code` per error; no bare `except`, no `except Exception` that swallows, no silent fallbacks.
- Validate all external input with Pydantic at the boundary. Fail loudly there.

**Code shape**
- Functions over 40 lines need a stated reason in a comment. Prefer small pure functions.
- No dead code, no speculative abstraction, no clever one-liners. `mypy --strict` clean; no `Any` and no `# type: ignore` without a reason on the same line.
- Dependency direction: interfaces (cli, voice) to agent core to API client to API. `agent/` must not import from `cli/`; `domain/` imports nothing from `api/` or `agent/`.

**Security and privacy**
- Confirmation codes: `secrets` module, unambiguous alphabet, entropy stated in docs (R-41).
- Not-found and wrong-details responses are byte-identical (R-38). Never lock a record (R-37).
- Never log name, DOB and code together; redact in the audit log (R-55). Secrets come from the environment only.
