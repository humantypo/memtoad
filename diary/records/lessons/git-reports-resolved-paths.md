---
{
  "date": "2026-11-29",
  "id": "git-reports-resolved-paths",
  "kind": "lesson",
  "level": "principle"
}
---
## git-reports-resolved-paths (November 29, 2026)

**Rule**: Before comparing or relativising a path against one git printed (`rev-parse --show-toplevel`), pass both through `realpath`. git resolves symlinks, and `abspath` doesn't.

**Why**: on macOS the temp directory is under `/var`, a symlink to `/private/var`. `memtoad migrate` computed each carried record's `source` with `relpath(abspath(file), toplevel)` and got `../../../../var/folders/…/diary/session_context.md` instead of `diary/session_context.md`. That is a wrong, machine-specific path written into a tracked record. Nothing errored; only a test asserting the exact value caught it.