---
{
  "date": "2026-12-01",
  "id": "a-check-must-not-block-its-own-remedy",
  "kind": "lesson",
  "level": "principle"
}
---
## a-check-must-not-block-its-own-remedy (December 1, 2026)

**Rule**: Before making a check an error that stops other actions, ask what legitimate edit can turn it on, and whether the action that clears it is one of those it stops. If so, check when the data is written, and only warn later.

**Why**: `memtoad check` made an open row's evidence an error unless a record held it verbatim, and every queue action requires a clean check. Correcting a typo in the quoted record therefore stopped every action, including the one that settles the row, and stopped rendering too. The rule had passed six steps of reviews and deliberate breaks, which test that a rule fires, not that people can get out of it.