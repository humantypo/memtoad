---
{
  "date": "2026-06",
  "id": "install-script-is-the-last-enforcement-point",
  "kind": "lesson",
  "level": "principle"
}
---
## install-script-is-the-last-enforcement-point (June 2026; superseded by committer-diary-prep-only)

**Rule**: Any workflow step that must happen before every commit belongs in CLAUDE.md — written there by the install script, not just documented in the README.

**Why**: After a fresh Memtoad install the user did a full work session and committed without running `/session-historian` — because CLAUDE.md had no instruction to do so. The README documented the workflow clearly, but README is read once at install time. CLAUDE.md is loaded into every session. The install script is the only moment where Memtoad can guarantee the instruction is placed where it will be seen. If the install script doesn't write it, no amount of documentation fixes the gap — the next session starts blind. (→ pre-commit-workflow-in-claude-md)