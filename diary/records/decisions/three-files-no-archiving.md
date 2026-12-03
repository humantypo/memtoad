---
{
  "date": "2026-06",
  "id": "three-files-no-archiving",
  "kind": "decision",
  "level": "principle"
}
---
## three-files-no-archiving (June 2026)

The diary is permanently three files. Files grow without bound; old content is never archived or rotated.

**Why**: The system this replaced (in the original project) grew to 35 files and 1.8MB through unbounded archiving triggered by file-length thresholds. The startup skill loaded only 3 of those 35 files, meaning the archive accumulated content that was never read. Modern context windows make file-length rotation obsolete. The value of the diary is always in three things: current state, design decisions, hard-won lessons — which map directly to three files. A fourth file is never justified.