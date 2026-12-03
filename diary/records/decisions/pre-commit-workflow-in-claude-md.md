---
{
  "date": "2026-06",
  "id": "pre-commit-workflow-in-claude-md",
  "kind": "decision",
  "level": "principle"
}
---
## pre-commit-workflow-in-claude-md (June 2026; superseded by committer-diary-prep-only)

The install scripts inject a 3-step pre-commit workflow block into the target project's CLAUDE.md as part of the Project Memory section.

**Why**: The workflow (tests → `/session-historian` → `git commit`) is only followed if it's visible at the moment a developer is about to commit. Documenting it in the README or install guide is insufficient — those are read once during setup. CLAUDE.md is loaded into every Claude Code session, making it the right place for any rule that must be enforced before every commit. Without this block, the first session after install ends in a commit that skips `/session-historian` and starts the next session blind. (→ private-mode-gitignores-claude-md)