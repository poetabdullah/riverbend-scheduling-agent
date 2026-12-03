---
name: transcript
description: Generate a sample conversation in transcripts/ from a REAL agent run driven by a scripted user. Never hand-write or edit a transcript. Use when asked to produce or refresh transcripts.
argument-hint: <flow name, e.g. book, cancel, reschedule, confirm, insurance, faq, edge-case>
disable-model-invocation: true
allowed-tools: Bash(uv run *), Read, Write
---
Flow: $ARGUMENTS

A transcript is evidence of real behaviour, so it must come from running the agent.

1. Check that a scripted-run entry point for the CLI exists (see README). If it does not, stop and say so; do not fabricate output.
2. Write the scripted user turns for the flow to a script file under `transcripts/scripts/` (user lines only; the agent's lines come from the run).
3. Run the agent against the in-process API with that script, using the recorded or scripted model by default. Use a live model only if the user asked and `ANTHROPIC_API_KEY` is set.
4. Save the output verbatim to `transcripts/<flow>.md`, with a header noting the date, the model (or "scripted"), and the commit.
5. Do not edit the agent's lines afterward. If the run shows a bug, report it instead of retouching the transcript.

Coverage target: one per core flow (booking, cancelling, rescheduling, confirming, insurance, FAQ) plus one edge case (R-79).
