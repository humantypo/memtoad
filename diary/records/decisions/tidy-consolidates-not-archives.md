---
{
  "date": "2026-08",
  "id": "tidy-consolidates-not-archives",
  "kind": "decision",
  "level": "principle"
}
---
## tidy-consolidates-not-archives (August 2026; superseded by tidy-curates-with-evidence)

`tidy` is a ninth skill that merges an architectural-decision entry with the earlier entry it explicitly reverses (`This reverses (→ slug)`) into one entry, in place. It matches only that authored phrase — never topic similarity or entry age — skips any pair where the older slug is still referenced elsewhere in the file, drafts the merge, and requires explicit user confirmation per pair before writing anything. It runs inline, not spawned, and only ever touches `architectural_decisions.md`.

**Why**: as the diary matures, `architectural_decisions.md` and `lessons_learned.md` are permanently append-only (→ three-files-no-archiving) — archiving by date or size was already tried once and rejected because archived content stopped being read (→ archive-files-are-never-read). That rules out pruning or rotating either file to control growth. But a decision-then-reversal pair is a case where two full entries describe one current fact, and collapsing them loses nothing — the reasoning arc survives compressed into a single WHY, and the old slug survives as a header annotation so nothing that referenced it goes stale. Scoping `tidy` to the explicit `reverses` phrase (rather than having it judge topical overlap) keeps it from ever guessing wrong about which entries are safe to fold; scoping it to `architectural_decisions.md` only reflects that `lessons_learned.md` has no equivalent supersession convention today. Inline execution (not spawned, unlike `skill-inventory`) is deliberate: the file it reads is small and bounded by design, and the merge is an editorial call the user should watch happen in the transcript, not receive as a finished diff from a subagent.