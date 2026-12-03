---
name: assumption
description: Record a decision for a gap in the requirements: append a well-formed A-NN entry to docs/ASSUMPTIONS.md and the matching REQUIREMENTS row. Use when the spec is silent and a decision is needed.
argument-hint: <short description of the gap>
allowed-tools: Read, Edit
---
Gap: $ARGUMENTS

1. Read `docs/ASSUMPTIONS.md` and `docs/REQUIREMENTS.md`. Take the next free A-NN and R-NN; never reuse or renumber.
2. If the decision is not already made by the user, propose it marked **PROPOSED** and stop for approval. Do not decide silently.
3. Append a table row to `docs/ASSUMPTIONS.md`: `A-NN | Gap | Options considered | Decision | Reasoning | Requirement IDs`. Include the rejected options and why. Mark uncertain claims as uncertain and cite only sources actually read.
4. Add the REQUIREMENTS row: one testable sentence, Source `Decision`, Status `decided`, link to A-NN, Enforced in and Test `TBD`.
5. Report the new IDs.
