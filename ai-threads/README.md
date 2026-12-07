# AI threads

The AI sessions used to build Part 1, committed as the submission asks (Clarification C-01). Claude Code was the only AI tool. Read them in this order:

| File | What it is |
|---|---|
| `part-1-session-1.md` | The main session, 2 to 8 December 2026: the questions to the organiser, the planning, every pull request from `[001]` to `[017]`, the reviews and their fixes. Converted from Claude Code's session log. |
| `part-1-session-2.md` | A short side session on 3 December in which the author asked Claude to find the session above. Converted from its session log. |
| `part-1.md` | Claude Code's own `/export` of the latest part of the main session. The session was compacted (the old turns were summarised to make room), so the export starts from that summary; `part-1-session-1.md` has the whole conversation. Included as exported, with the redactions below. |

The files are numbered by when each session started. The converted files are a snapshot of the session logs taken while the session was still running, so the last steps of this change (its commit and pull request) are not in them.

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
