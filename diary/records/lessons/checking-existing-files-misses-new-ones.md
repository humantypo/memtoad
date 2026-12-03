---
{
  "date": "2026-11-30",
  "id": "checking-existing-files-misses-new-ones",
  "kind": "lesson",
  "level": "principle"
}
---
## checking-existing-files-misses-new-ones (November 30, 2026)

**Rule**: A safety check that walks the files on disk says nothing about a file the next step creates. Any code that writes a new file must ask the same question about the path it is about to write, before writing it.

**Why**: `memtoad check` verifies with git that every file under `local/` is ignored, and the renderer ran `check` first. But the session view didn't exist yet. With an ignore rule that negated that one path, `check` passed and the renderer then wrote private state into a file git would commit. The sentinel test missed it because its ignore rule had no negation; a review found it.