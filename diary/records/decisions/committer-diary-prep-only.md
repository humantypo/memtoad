---
{
  "date": "2026-08",
  "id": "committer-diary-prep-only",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "install-script-is-the-last-enforcement-point",
    "pre-commit-workflow-in-claude-md"
  ]
}
---
## committer-diary-prep-only (August 2026, supersedes committer-owns-commit-discipline)

`committer` no longer drafts commit messages or runs `git commit`. It does Steps 1–3 only — assess FULL/LIGHTWEIGHT mode, update the diary, stage `diary/` — then stops. Enforcement that the diary gets staged before a commit moves to a plugin-shipped hook (`hooks/check-diary-staged.sh`, `PreToolUse` on `Bash`) that denies `git commit` until `diary/` has staged changes (or the commit is documentation-only). The FULL/LIGHTWEIGHT cadence that `committer`'s removed commit step used to record went first to a companion `PostToolUse` hook writing a per-machine `historian_state.json`. Since 2.0 it is a `Last full review:` line in this file, counted with git (→ review-cadence-from-git-marker).

**Why**: drafting and executing `git commit` was scope creep — every agent harness already knows how to commit unprompted, so that half of `committer` was redundant, dead weight relative to Memtoad's stated mission of capturing project *why*, not orchestrating git. Worse, the only thing that had been guaranteeing the diary got updated before a commit was an advisory line in each project's `CLAUDE.md` ("run `/committer` before committing") — easy to silently skip precisely because committing is a default behavior models reach for without being told. A plugin hook enforces the same guarantee at the harness level instead of at the model-compliance level, and (unlike CLAUDE.md instructions) it ships and updates with the plugin itself via `claude plugin update` — no per-project injection required. Originally (June 2026) `committer` owned the full session-historian-then-commit workflow as a single atomic operation, because a two-command manual order (`/session-historian` then `git commit`) was easy for users to get wrong — but that problem turned out to be better solved by the hook than by folding commit execution into the skill.