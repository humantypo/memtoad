---
{
  "date": "2026-11-18",
  "id": "gated-paths-make-bad-change-signals",
  "kind": "lesson",
  "level": "principle"
}
---
## gated-paths-make-bad-change-signals (November 18, 2026)

**Rule**: Never derive "when did X last happen" from changes to a path that another mechanism forces into every commit. Check which hooks, gates or tools touch the path before using its history as a signal; use a marker that changes only when X happens.

**Why**: the plan for a shared historian cadence was "the last commit touching `diary/`", and it was approved before anyone noticed the conflict. The commit gate (`check-diary-staged.sh`) denies any non-doc commit unless `diary/` is staged, and with enhanced memory a mere `search` dirties the store's sqlite file. So nearly every commit touches `diary/`, the count since stays near zero, and the time-based FULL triggers silently never fire. Nothing would have errored; capture would just have quietly thinned. The fix was a dedicated `Last full review:` line (→ review-cadence-from-git-marker).