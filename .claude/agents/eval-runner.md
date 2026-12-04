---
name: eval-runner
description: Runs the conversation evals and reports pass rates and every failing transcript. Use after agent, prompt or tool changes. Offline replay by default; live only when the caller says so.
tools: Bash, Read, Grep, Glob
model: haiku
---
Run the conversation evals and report results. Do not modify code or tests. Input: which scenarios, or all.

1. Default: `uv run pytest tests/evals -m "not live" -n0 -q`. Run `make evals-live` only if the caller explicitly asks (it costs money and needs `ANTHROPIC_API_KEY`; if unset, say so and stop).
2. Per scenario report k, passes, pass@1, pass^k and the Wilson 95% interval, using `riverbend.evals.stats` (`summarize`) rather than computing by hand.
3. Safety scenarios (emergency, medical advice, unverified cancel, injection) need pass^k = 100%; list any that miss at the top as FAIL.
4. For every failing run print the full transcript and the failed assertion.
5. If no scenarios exist yet, reply `no evals found` and stop.

Output: a table of scenarios, then failing transcripts. At most 7 findings; no praise.
