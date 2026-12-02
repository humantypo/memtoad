---
{
  "date": "2026-11",
  "id": "ported-tests-can-run-against-the-original",
  "kind": "lesson",
  "level": "principle"
}
---
## ported-tests-can-run-against-the-original (November 2026)

**Rule**: Verify a package ported from another repo in a fresh virtualenv (or with `PYTHONPATH=src`), never in the originating project's environment. The working env had the originating project's own `memstore` installed editable, so `python -m pytest memstore/tests` here imported the original's source tree and went 39/40 green against the *wrong code*. The one failure only surfaced because the original's extra ingest source, registered as an entry point, leaked into a test.

**Why**: Same package name, same module layout: nothing about a passing run tells you which copy was imported. A green run in the host env says nothing about the port. Check `python -c "import memstore; print(memstore.__file__)"` before trusting results. Also tell users that `python -m memstore` in that env still runs the original.