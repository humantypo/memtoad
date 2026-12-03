---
{
  "date": "2026-06",
  "id": "grill-me-reads-diary-first",
  "kind": "decision",
  "level": "principle"
}
---
## grill-me-reads-diary-first (June 2026)

The grill-me skill reads all three diary files before asking its first question.

**Why**: The interrogation is only useful if it's grounded in current project constraints. Without Phase 0, grill-me might spend cycles on questions the diary already answers ("how will you handle X?") or miss opportunities to surface "we already decided this" before the user re-litigates a closed decision. The diary read is cheap; the rework from an uninformed interview is not. This is the key integration point between session-historian (which writes the diary) and grill-me (which reads it).