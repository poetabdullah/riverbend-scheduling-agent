#!/usr/bin/env bash
# PostToolUse hook: format and lint only the Python file that was just edited. Fast and scoped.
set -u
command -v jq >/dev/null 2>&1 || exit 0
command -v uv >/dev/null 2>&1 || exit 0
f=$(jq -r '.tool_input.file_path // empty')
case "$f" in
  *.py) ;;
  *) exit 0 ;;
esac
[ -f "$f" ] || exit 0
cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
uv run --quiet ruff format "$f" >/dev/null
if ! out=$(uv run --quiet ruff check --fix "$f" 2>&1); then
  echo "$out" >&2
  exit 2
fi
