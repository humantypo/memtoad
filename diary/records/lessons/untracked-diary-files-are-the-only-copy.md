---
{
  "date": "2026-11-18",
  "id": "untracked-diary-files-are-the-only-copy",
  "kind": "lesson",
  "level": "principle"
}
---
## untracked-diary-files-are-the-only-copy (November 18, 2026)

**Rule**: Before trimming or rewriting a diary file, check whether git tracks it (`git ls-files --error-unmatch`). In hybrid mode `session_context.md` is untracked, and in private mode the whole `diary/` is, so whatever a rewrite drops is gone for good. Show the user what will be dropped.

**Why**: the first curation proposal said dropped session notes were safe because "everything else lives in git". The red team pointed at this repo's own `.gitignore`, which ignores `diary/session_context.md`. The recommended team mode is exactly the one where the claim is false. An automatic, unconfirmed trim would have lost notes with nobody seeing it (→ session-log-is-active-work).