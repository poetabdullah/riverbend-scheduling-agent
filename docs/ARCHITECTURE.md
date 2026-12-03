# Architecture

TODO: fill in as the code lands. Headings are fixed so the structure stays stable.

## Components
Dependency direction: interfaces (CLI now, voice later) to agent core to API client to API. The agent core knows nothing about text or voice (R-09). TODO: diagram.

## How the agent calls the API
Over HTTP via httpx; in-process ASGI transport by default, `--api-url` for a running server. TODO.

## Two-phase commit
`prepare_*` returns a read-back and a pending id; `commit_*` needs a following user turn that affirms (R-31). TODO.

## Time and clock
One source for the hospital time zone, timezone-aware datetimes, injectable clock (R-58, R-60, R-103). TODO.

## Prompting and caching
Versioned system prompt in its own file; static prompt and tool definitions first and cached, dynamic state last. TODO.

## Governance and risk register (NIST AI RMF: Govern, Map, Measure, Manage)
| Risk | Control | Test proving it | Requirements |
|---|---|---|---|
| Wrong booking | TODO | TODO | TODO |
| Privacy leak | TODO | TODO | TODO |
| Hallucinated slot | TODO | TODO | TODO |
| Medical advice | TODO | TODO | TODO |
| Missed emergency | TODO | TODO | TODO |

## Measurement
Each eval scenario runs k times; report pass@1, pass^k and a Wilson 95% interval. TODO: results.

## Trade-offs
TODO.
