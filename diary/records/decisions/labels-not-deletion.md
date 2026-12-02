---
{
  "date": "2026-11-18",
  "id": "labels-not-deletion",
  "kind": "decision",
  "level": "principle"
}
---
## labels-not-deletion (November 18, 2026)

An entry that stops being true keeps its text and gets a label inside its heading's date parenthetical: `superseded by <slug>` (the target may be in either file) or `retired <Mon YYYY>: <reason>` (one clause, at most 120 characters, no parentheses). An unlabelled entry is in force; there is no `active` status. Labels are applied at two moments only: by `session-historian` when it writes an entry, after asking whether the new entry replaces, retires or amends an existing one (an amendment corrects the old entry and leaves it in force); and by `/tidy` on demand. There are no profiles, schedules, counters or age rules, and no purge. With enhanced memory the label lives in the markdown only, the Index lists labelled entries last under "No longer in force", and `memstore set-label` applies one.

**Why**: the owner had cleaned stale material out of diaries by hand for years, and the cost that drove it was correctness, not size: an entry that still reads as a current rule after a reversal or a removal misleads every later session. Deleting it would lose the record of what was tried and why it stopped working, which is half of what the diary is for. Deleting from the store would not even shrink the repository, since git keeps the old blobs. A first design (lifecycle states, four evidence tiers, five triggers, Archive/Balanced/Lean profiles) was red-teamed by a second model and cut down. A positive `active` status goes stale on its own. Age plus disuse needs per-machine state and is how the predecessor lost its early lessons (→ archive-files-are-never-read). A prompt at the end of the historian run arrives just before a commit, where it gets rubber-stamped. With the session-log rule fixed and capture depth free under the store, there was nothing left for a profile to set. The capture-time question is the strongest signal because the session that made a change knows what it replaced. Labels work in plain mode too, since a label deletes nothing.