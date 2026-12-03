---
{
  "date": "2026-12-02",
  "id": "a-precondition-must-survive-the-steps-before-it",
  "kind": "lesson",
  "level": "principle"
}
---
## a-precondition-must-survive-the-steps-before-it (December 2, 2026)

**Rule**: When a tool tells the user to do something before running it, run that step on real data and then the tool, and check that the step doesn't trip the tool's own preconditions.

**Why**: `memtoad upgrade` asks for a `memstore export` first, and refuses while a file it will replace has uncommitted changes. Opening the store to export it rewrites `chroma.sqlite3`, which git tracks, so every real upgrade would have stopped on the export it had just asked for. The fixtures' store was a plain file that nothing opened; only a run on copies of real projects showed it. See also → a-check-must-not-block-its-own-remedy.