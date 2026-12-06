---
{
  "date": "2026-12-06",
  "id": "migrate-ids-from-the-leading-slug",
  "index": "Without a store, a migrated entry's id is its heading's leading slug, even when text follows the date",
  "kind": "decision",
  "level": "detail"
}
---
## migrate-ids-from-the-leading-slug (December 6, 2026)

When a 2.0 diary has no store, `memtoad migrate` takes an entry's id from the leading kebab-case slug of its heading, and its date from the parenthetical right after it, even when more text follows the date: `## some-rule (July 2026) (→ ADR-0001)` becomes `some-rule`, dated 2026-07. Ids are lowercased. With a store, the slug the store recorded stands. The independent comparison follows the same rule.

**Why**: text after the date makes 2.0's slug rule fold the date into the slug (`some-rule-july-2026`). Without a store nothing ever recorded that slug, and the author's cross-references use the leading one, so the folded slug would break every `(→ some-rule)` that points at the entry.
