---
{
  "date": "2026-11-18",
  "id": "tidy-curates-with-evidence",
  "kind": "decision",
  "level": "principle",
  "supersedes": [
    "tidy-consolidates-not-archives"
  ]
}
---
## tidy-curates-with-evidence (November 18, 2026)

`/tidy` curates both `architectural_decisions.md` and `lessons_learned.md`. It looks for four kinds of candidate:
- an explicit `This reverses (→ slug)` pair;
- supersession that was never written down, which it must quote from the later entry;
- retirement, with the check that proves the subject is gone named;
- an owner-stated retirement.

It can also propose a minimal correction to an entry still in force. Lessons get stricter rules: retire one only when the hazard itself can no longer occur, prefer `superseded by` when a later entry carries its rule forward, and never retire one that another entry references. Every proposal comes with evidence and is applied only on confirmation. It never acts on age or topic similarity, and never runs on a schedule or at the end of another skill. In a plain diary it still folds reversal pairs. With enhanced memory it labels the older entry instead, and never folds or deletes a digest. This reverses (→ tidy-consolidates-not-archives).

**Why**: the narrow 1.3 scope (explicit reversal pairs, decisions only) missed most of what goes stale. In this repo, two decisions still prescribed install scripts that no longer existed, and a later decision had replaced an approach without naming it. Neither shows up as a `This reverses` pair. Requiring evidence, and a quote for unrecorded supersession, keeps it from guessing on topic similarity, which was the original reason for the narrow scope. Folding is unsafe with the store: the older entry is already archived, and removing its digest leaves an archived entry that only a lucky search reaches, which `check-pointers` now reports as an error.