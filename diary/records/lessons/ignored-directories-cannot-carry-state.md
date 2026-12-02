---
{
  "date": "2026-11-30",
  "id": "ignored-directories-cannot-carry-state",
  "kind": "lesson",
  "level": "principle"
}
---
## ignored-directories-cannot-carry-state (November 30, 2026)

**Rule**: Never derive a setting from the presence of a gitignored file or directory. A fresh clone doesn't have it, so the clone reads as the opposite setting. Derive it from something that is committed, such as the ignore rule itself.

**Why**: the 3.0 design derived the tracking mode from which of `records/` and `local/` exist. In Hybrid, `local/` is ignored, so a teammate's clone holds only `records/` and reads as Shared. The next session would then have written private state into a tracked file. Every test passed, because each built both directories by hand; only cloning a real repository showed it.