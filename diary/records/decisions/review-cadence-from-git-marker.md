---
{
  "date": "2026-11-18",
  "id": "review-cadence-from-git-marker",
  "kind": "decision",
  "level": "principle"
}
---
## review-cadence-from-git-marker (November 18, 2026)

The FULL/LIGHTWEIGHT cadence is no longer stored per machine. Every FULL historian run sets a `Last full review: <Month D, YYYY>` line near the top of this file. `/committer` counts commits since the last commit that changed that line (`git log -1 -G'^Last full review:' -- diary/architectural_decisions.md`, then `git rev-list --count`).
- A missing line or a shallow clone means "never", which forces FULL.
- In private mode, where the diary is untracked, it counts commits since the line's date instead.
- `hooks/record-commit.sh` and `historian_state.json` were removed. This amends (→ committer-diary-prep-only).

**Why**: the owner wanted the capture state shared and coordinated across contributors. Committing `historian_state.json` as it was would have caused three problems:
- The PostToolUse hook rewrites it after every commit, so the working tree would always be dirty.
- Under `diary/`, staging it alone would satisfy the commit gate with no real diary update.
- Its counter would conflict on every merge.

Deriving from "the last commit touching `diary/`" was approved first, then found broken before it was built: the gate forces `diary/` into nearly every commit, so the count would stay near zero and the 5-commit and 3-day triggers would never fire (→ gated-paths-make-bad-change-signals). A dedicated line changes only on FULL runs, so curation edits to the same file don't reset it. The private-mode date fallback errs toward FULL. `skill_inventory_state.json` stays per machine on purpose: it describes that machine's installed skills.