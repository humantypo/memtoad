---
{
  "date": "2026-12-17",
  "id": "test-a-shared-rule-on-its-hard-case",
  "index": "When two independent implementations follow one rule, test both on the input that tells the rule apart from its neighbours",
  "kind": "lesson",
  "level": "detail"
}
---
## test-a-shared-rule-on-its-hard-case (December 17, 2026)

**Rule**: When two pieces of code that share nothing must follow the same rule, as `memtoad migrate` and `compare_migration.py` do, give their common test the input that separates the rule from the nearest wrong one, and assert on both.

**Why**: migrate-ids-from-the-leading-slug says a 2.0 heading's date is the parenthetical right after the author's slug, and that the comparison follows the same rule. The comparison actually took the last dated parenthetical. The test's headings had text after the date, `(→ ADR-0001)` and an unparenthesised `SUPERSEDED July 2026`, but never a second dated parenthetical, so both rules gave the same answer. A real diary with `(July 2026) — ⛔ SUPERSEDED (August 6, 2026)` stopped its upgrade.
