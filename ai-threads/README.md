# AI threads

The AI sessions used to build Part 1 and Part 2, committed as the submission asks (Clarification C-01). Claude Code was the only AI tool. Part 1 comes first; Part 2 is [below](#part-2). For Part 1, read in this order:

| File | What it is |
|---|---|
| `part-1-session-1.md` | The main session, 2 to 8 December 2026: the questions to the organiser, the planning, every pull request from `[001]` to `[017]`, the reviews and their fixes. Converted from Claude Code's session log. |
| `part-1-session-2.md` | A short side session on 3 December in which the author asked Claude to find the session above. Converted from its session log. |
| `part-1.md` | Claude Code's own `/export` of the latest part of the main session. The session was compacted (the old turns were summarised to make room), so the export starts from that summary; `part-1-session-1.md` has the whole conversation. Included as exported, with the redactions below. |

The files are numbered by when each session started. The converted files are a snapshot of the session logs taken while the session was still running, so the last steps of this change (its commit and pull request) are not in them.

## Part 2

The AI sessions used to build Part 2 (the voice interface), 9 to 11 December 2026. Claude Code was again the only AI tool. `part-2-session-1.md` is the main session; each of the others is one subagent the main session started (reviewers, research, and the parallel builders), numbered with the main session by when it began. Unlike Part 1, the subagents' own logs are included here, not only their reports. Read the main session first.

| File | What it is |
|---|---
| `part-2-session-1.md` | The main session, 9 to 11 December 2026: the voice interface, the edge-case catalogue, every pull request from `[019]` to `[037]`, the reviews and their fixes, and this change. Converted from its session log. |
| `part-2-session-2.md` | A subagent of the main session (principal-engineer-reviewer): Review voice skeleton code diff. Its brief and its full work, converted from its own log. |
| `part-2-session-3.md` | A subagent of the main session (qa-reviewer): QA review voice skeleton. Its brief and its full work, converted from its own log. |
| `part-2-session-4.md` | A subagent of the main session (Explore): Map domain and API rules per flow. Its brief and its full work, converted from its own log. |
| `part-2-session-5.md` | A subagent of the main session (Explore): Map agent-layer conversation behaviours. Its brief and its full work, converted from its own log. |
| `part-2-session-6.md` | A subagent of the main session (Explore): Map voice layer and TTS number problem. Its brief and its full work, converted from its own log. |
| `part-2-session-7.md` | A subagent of the main session (qa-reviewer): QA review of the edge-case matrix. Its brief and its full work, converted from its own log. |
| `part-2-session-8.md` | A subagent of the main session (principal-engineer-reviewer): Review affirmation gate change. Its brief and its full work, converted from its own log. |
| `part-2-session-9.md` | A subagent of the main session (principal-engineer-reviewer): Review speech rendering and guard code. Its brief and its full work, converted from its own log. |
| `part-2-session-10.md` | A subagent of the main session (qa-reviewer): QA review of speech tests and docs. Its brief and its full work, converted from its own log. |
| `part-2-session-11.md` | A subagent of the main session (principal-engineer-reviewer): Review phonemizer and espeak wrapper. Its brief and its full work, converted from its own log. |
| `part-2-session-12.md` | A subagent of the main session (qa-reviewer): QA review of pronunciation tests and docs. Its brief and its full work, converted from its own log. |
| `part-2-session-13.md` | A subagent of the main session (web-fetch): Read official interruption docs. Its brief and its full work, converted from its own log. |
| `part-2-session-14.md` | A subagent of the main session (principal-engineer-reviewer): Review interruption handling code. Its brief and its full work, converted from its own log. |
| `part-2-session-15.md` | A subagent of the main session (qa-reviewer): QA review of interruption tests and docs. Its brief and its full work, converted from its own log. |
| `part-2-session-16.md` | A subagent of the main session (web-fetch): Fetch LiveKit and Pipecat idle-handling docs. Its brief and its full work, converted from its own log. |
| `part-2-session-17.md` | A subagent of the main session (principal-engineer-reviewer): Review lifecycle policy and session wiring. Its brief and its full work, converted from its own log. |
| `part-2-session-18.md` | A subagent of the main session (qa-reviewer): QA review of lifecycle tests and docs. Its brief and its full work, converted from its own log. |
| `part-2-session-19.md` | A subagent of the main session (qa-reviewer): Audit docs claims against code. Its brief and its full work, converted from its own log. |
| `part-2-session-20.md` | A subagent of the main session (general-purpose): [027] Emergency wording variants. Its brief and its full work, converted from its own log. |
| `part-2-session-21.md` | A subagent of the main session (general-purpose): [028] Worker restart once. Its brief and its full work, converted from its own log. |
| `part-2-session-22.md` | A subagent of the main session (general-purpose): [029] Domain business rules. Its brief and its full work, converted from its own log. |
| `part-2-session-23.md` | A subagent of the main session (general-purpose): [030] Spoken-input parsing and mishearing. Its brief and its full work, converted from its own log. |
| `part-2-session-24.md` | A subagent of the main session (general-purpose): [031] Failure modes in page and session. Its brief and its full work, converted from its own log. |
| `part-2-session-25.md` | A subagent of the main session (general-purpose): [032] Fix the junit.xml scanner flake. Its brief and its full work, converted from its own log. |
| `part-2-session-26.md` | A subagent of the main session (general-purpose): [033] SQLite hardening and benchmark. Its brief and its full work, converted from its own log. |
| `part-2-session-27.md` | A subagent of the main session (web-fetch): Read current Claude API docs for upgrades. Its brief and its full work, converted from its own log. |

The converted files were made and redacted the same way as Part 1's (below), with these differences:

- The main session's file is a snapshot of its log taken while it was still running, so the last steps of this change (its commit and pull request) are not in it.
- Seven of the subagents (`[027]` to `[033]`) were stopped by the author before they finished; their files end where they were stopped, and only four of those pieces of work became pull requests (two were merged, two were closed); the other three were deleted and are listed as known limitations in `docs/VOICE.md`.
- The word `Oscar` (the phonetic alphabet's O, spoken in the voice replies) was redacted to `[name]` where it appears, because it is also one of the personal terms.
- Any `/Users/<name>` home folder, including the CI runner's, became `~`.
- A line that looks like `@pytest.mark.parametrize(...)` may have an `[email]` in it: the redaction took a pattern in a code snippet for an address.

## How the converted files were made

Each session log (`~/.claude/projects/<project>/*.jsonl`) was converted to markdown by a one-off script that is not part of the repository.

- **Kept in full:** the author's messages, Claude's replies, the subagent review reports that came back into the conversation, and the summaries written at each compaction.
- **One line each:** tool calls (the tool and its main argument). Tool output is cut to its first 3 lines.
- **Left out:** Claude's thinking blocks, and text the tool injects into the conversation (the project instructions it reloads, tool lists, reminders and background-task notices), which repeats hundreds of times and is not either side's words.
- **Not included:** the separate transcripts of the subagents (only their reports are, as the author's session received them), and API-request bookkeeping records.

## What was redacted

Every file here was redacted by the same rules (and `tests/unit/test_ai_threads.py` checks them):

- email addresses (the organiser's, the author's and one stray other identity) became `[email]`; public `noreply` addresses are kept;
- the organiser's name became `[reviewer]`, the author's first name and one stray git handle became `[name]`;
- the home folder `/Users/<user>/` became `~/` (also in the log-folder spelling `-Users-<user>-`);
- the machine's hostname became `[hostname]`.

The assignment's own wording is kept, and so is the organiser's pasted reply to the author's questions, apart from the name and address above. No API key appears: the only `sk-ant-` strings are the obvious fakes in this repository's tests.
