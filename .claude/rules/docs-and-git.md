---
paths:
  - "docs/**"
  - "README.md"
  - "transcripts/**"
---
# Docs and git rules

**Docs**
- README must run as written: prerequisites, setup, one run command, one test command, env vars. After any command or env change, re-read it and run what it says.
- `docs/REQUIREMENTS.md` rows: one testable sentence; status `stated`, `confirmed` or `decided`; every `decided` row links an A-NN. Fill Enforced in and Test when code and tests land. IDs are never renumbered or reused.
- `docs/ASSUMPTIONS.md` entry: Gap, Options considered, Decision, Reasoning, Requirement IDs. Mark uncertain claims as uncertain; cite only sources actually read.
- `docs/API.md` and `docs/ARCHITECTURE.md` describe what exists. Remove a TODO only when the section is true.
- Transcripts come from real runs via `/transcript`; never hand-edit one to improve it.
- The repo is public: no secrets, no correspondence, no assignment-page text, no real personal data (R-81).

**Commits**
- Small, one logical change each. Subject imperative, 72 characters or fewer; body explains why. History should read as a story.
- Never force-push. Never commit `.env*`, `.local/`, or generated caches. `test-results/` is committed.
- Do not commit unless asked.
