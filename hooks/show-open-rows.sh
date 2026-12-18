#!/bin/bash
# SessionStart hook (every source: startup, resume, clear, compact, fork). Prints the override queue's open rows, one
# line each, so Claude shows them to the user: sessions run for days across compactions without /startup, and an open
# row nobody sees is never settled. Prints nothing, and never fails, when the project has no 3.x diary, when python3 is
# missing or older than 3.9, or when no row is open. What a SessionStart hook prints goes into Claude's context.

input=$(cat)
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

event_source=$(python3 -I -c 'import json, sys; print(json.load(sys.stdin).get("source") or "")' <<<"$input" 2>/dev/null)
dir=${CLAUDE_PROJECT_DIR:-}
if [[ -z "$dir" ]]; then
  dir=$(python3 -I -c 'import json, sys; print(json.load(sys.stdin).get("cwd") or "")' <<<"$input" 2>/dev/null)
fi
if [[ -z "$dir" ]] || ! cd "$dir" 2>/dev/null; then
  exit 0
fi

# A 3.x diary only: a 1.x or 2.0 diary has no queue, and /upgrade is the committer hook's to point at.
if [[ ! -d diary/records && ! -d diary/local ]]; then
  exit 0
fi

if ! python3 -I -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
  exit 0
fi

# `--brief` exits 0 whenever it ran, rows or not. A crash must not look like an empty queue: an open row would vanish.
# After a compaction the task in hand goes on; the rows are named without asking to stop it.
flags=(--brief)
if [[ "$event_source" == "compact" ]]; then
  flags+=(--after-compaction)
fi
out=$(python3 -I "$here/../memtoad/run.py" queue list "${flags[@]}" 2>/dev/null)
status=$?
if [[ -n "$out" ]]; then
  printf '%s\n' "$out"
elif [[ $status -ne 0 ]]; then
  echo "MEMTOAD: the override queue couldn't be read, so open rows may be missing. Tell the user, and run \`memtoad queue list\` (or /startup) to see why."
fi
exit 0
