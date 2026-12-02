---
{
  "date": "2026-11-29",
  "id": "escape-sequences-can-land-as-literal-characters",
  "kind": "lesson",
  "level": "principle"
}
---
## escape-sequences-can-land-as-literal-characters (November 29, 2026)

**Rule**: After writing code that names an invisible character by its escape (`\ufeff`, zero-width spaces, `\u00a0`), grep the file for the escape text itself. If it isn't there, the character was written literally; replace it with the escape.

**Why**: in memtoad's `fmt.py`, `text.startswith("\ufeff")` was written as a literal byte-order mark between the quotes. The code worked, and the tests for rejecting a BOM passed, so nothing failed. But the check was invisible in the editor and in diffs, and a later edit could delete or retype it without anyone seeing. It was found only because `grep -n ufeff` returned nothing.