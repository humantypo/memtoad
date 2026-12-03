---
{
  "date": "2026-11-30",
  "id": "test-the-steady-state",
  "kind": "lesson",
  "level": "principle"
}
---
## test-the-steady-state (November 30, 2026)

**Rule**: Test a workflow from the state it leaves behind, not only from a fresh start: run it, commit everything, and run it again with nothing to do.

**Why**: the 3.0 committer and the commit hook were tested together in all three modes, and passed. Each run began from a newly migrated, untracked tree, so there was always something to stage. On a second commit in a Shared project, committer had nothing to stage, and the hook denied the commit and said to run committer. A review found it; the pilot would have hit it on the first day.