---
{
  "date": "2026-11-18",
  "id": "check-before-the-side-effect",
  "kind": "lesson",
  "level": "principle"
}
---
## check-before-the-side-effect (November 18, 2026)

**Rule**: A guard against an irreversible side effect must run before the call that causes it. Find out what the call does on its own (open, connect, import, init) before placing the check after it.

**Why**: memstore's chromadb version guard ran after `chromadb.PersistentClient(path=...)`, and constructing that client is what applies migrations to the store. So the guard refused only after the one-way change had already happened, and a passing test of the refusal hid that. Only an experiment showed it: a store with one migration removed was immediately re-migrated on open. The fix reads the store's state with plain `sqlite3` first (→ store-compatibility-from-migrations).