#!/bin/bash
# PreToolUse hook (Bash matcher). Denies `git commit` until diary/ is staged,
# unless every staged path is documentation-only (mirrors the skip-list in
# skills/committer/SKILL.md) or the project hasn't adopted Memtoad's diary
# convention at all, or git ignores the whole diary (Private), where nothing
# could be staged. With 3.0 records a commit may need no diary change, so it
# denies only when a diary change git tracks is left unstaged.

input=$(cat)
command=$(jq -r '.tool_input.command // empty' <<<"$input")
cwd=$(jq -r '.cwd // empty' <<<"$input")

if [[ -z "$command" || -z "$cwd" ]]; then
  exit 0
fi

# Only act on `git commit` invocations.
if [[ ! "$command" =~ (^|[[:space:];\&\|])git[[:space:]]+commit([[:space:]]|$) ]]; then
  exit 0
fi

if ! cd "$cwd" 2>/dev/null; then
  exit 0
fi

# Project hasn't adopted the diary convention — don't gate it.
if [[ ! -d diary ]]; then
  exit 0
fi

staged=$(git diff --cached --name-only 2>/dev/null)

if [[ -z "$staged" ]]; then
  exit 0
fi

diary_staged=false
non_doc_staged=false

while IFS= read -r path; do
  if [[ -z "$path" ]]; then
    continue
  fi
  case "$path" in
    diary/*)
      diary_staged=true
      ;;
    CLAUDE.md|.claude/*)
      : # doc-only, always allowed
      ;;
    *.md)
      # Root-level *.md is doc-only; nested *.md (commands/, skills/, etc.)
      # is not, matching the skip-list in skills/committer/SKILL.md.
      if [[ "$path" == */* ]]; then
        non_doc_staged=true
      fi
      ;;
    *)
      non_doc_staged=true
      ;;
  esac
done <<<"$staged"

if [[ "$diary_staged" == true || "$non_doc_staged" == false ]]; then
  exit 0
fi

# Only an exit of 0 means "ignored". A failure (128) is no answer, and falls
# through to the deny below.
if git check-ignore -q --no-index diary/memtoad-probe 2>/dev/null; then
  exit 0
fi
# What the committer stages, by name (TRACKED_VIEWS in memtoad/src/memtoad/scope.py):
# a stray file elsewhere in diary/ is for `memtoad check` to report, not a diary change.
if [[ -d diary/records || -d diary/local ]]; then
  if left=$(git status --porcelain -- diary/records diary/architectural_decisions.md \
      diary/lessons_learned.md diary/session_context.md 2>/dev/null) && [[ -z "$left" ]]; then
    exit 0
  fi
fi

if [[ -d diary/records || -d diary/local ]]; then
  reason="Diary changes are not staged. Run /memtoad:committer first to update and stage diary/, then commit."
else
  reason="This project still has a Memtoad 1.x or 2.0 diary, which this version of the skills no longer writes. Run /memtoad:upgrade to move it to 3.0, or stage diary/ by hand for this commit."
fi
jq -n --arg reason "$reason" '{
  hookSpecificOutput: {
    hookEventName: "PreToolUse",
    permissionDecision: "deny",
    permissionDecisionReason: $reason
  }
}'
exit 0
