---
{
  "date": "2026-12-02",
  "id": "upgrade-leaves-a-clean-install",
  "kind": "decision",
  "level": "principle"
}
---
## upgrade-leaves-a-clean-install (December 2, 2026)

Moving to 3.0 is one command, `memtoad upgrade` (the `/upgrade` skill), and when it finishes nothing from 1.x or 2.0 is left in the project: no originals beside the records, no store, no old skill copies or setup notes. The 3.0 skills read records only.
- It says what it will create, delete and edit before it does anything, and changes nothing without `--yes`.
- What it deletes is backed up outside the project first, and must be committed when git tracks it, so git keeps it too. A file only it deletes and git never had, such as Hybrid's `session_context.md`, is named as backup-only.
- It deletes only what it can recognise: a 1.x skill copy byte for byte as shipped, a `CLAUDE.md` section memtoad wrote. Anything edited is listed for the owner, never touched.
- It stops rather than guesses, and a store holding rows that aren't diary entries is deleted only with `--drop-store`.

**Why**: the owner asked that pulling 3.x and running the migrator leave a clean install. Keeping originals next to the records (design revision 6's cut-over) left two sources that could drift, and 2.0 paths in every skill kept two ways of working alive. The no-loss requirement is met by checking the migration twice, once in a scratch directory and once in place, and by the backup, not by leaving old files in the tree.