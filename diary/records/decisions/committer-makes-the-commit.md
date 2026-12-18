---
{
  "date": "2026-12-13",
  "id": "committer-makes-the-commit",
  "index": "/committer captures if needed, checks, renders, stages and commits; the hook stays as the backstop for other commits",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "committer-diary-prep-only"
  ]
}
---
## committer-makes-the-commit (December 13, 2026)

`/committer` is the diary capture followed by the commit. It runs `session-historian` inline when this session's work hasn't been captured (running `/committer` is the request for it), then `memtoad check` and `memtoad render`, stages the diary by name with the `git add` line `check` prints (`records/` and the views, never all of `diary/`, from 3.2.0), stages the work (what is already staged, or the files the user names when asked; never `git add -A`), writes the message and runs `git commit`. It doesn't push. Run by a project's own committer skill as its diary step, it stops after staging the diary and hands back, so that skill's review and audits still come before its commit. The plugin-shipped hook (`hooks/check-diary-staged.sh`, `PreToolUse` on `Bash`) stays the backstop: it denies any `git commit` made while a change to `records/` or a view is unstaged, so a commit made outside `/committer` can't leave the diary behind. The Project Memory section bootstrap and upgrade write into `CLAUDE.md` says to run `/committer` to commit (`memtoad:version:5`, from 3.1.0); `/upgrade` in a 3.0 project replaces 3.0's version 4, which said "before a commit".

**Why**: from 1.2.0 through 3.0.0 the skill said "Does not create the commit" and its command said "Do not commit", so `/committer` never made a commit, though the owner meant it to. The hook's rule, don't commit while diary changes are unstaged, was read as don't commit.
