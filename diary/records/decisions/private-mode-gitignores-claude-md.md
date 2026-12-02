---
{
  "date": "2026-06",
  "id": "private-mode-gitignores-claude-md",
  "kind": "decision",
  "level": "principle"
}
---
## private-mode-gitignores-claude-md (June 2026)

In private mode, `/bootstrap` (step 0c) adds `CLAUDE.md` to `.gitignore` alongside `diary/`.

**Why**: In private mode each contributor manages their own diary locally — but the CLAUDE.md Project Memory section now contains Memtoad-specific workflow instructions (Memtoad slash commands and the commit-gate note). Pushing that content to teammates who haven't installed Memtoad produces confusing slash commands that don't exist for them and a pre-commit instruction they can't follow. Gitignoring CLAUDE.md in private mode keeps Memtoad's footprint fully local to the contributor who chose private tracking. Shared and hybrid modes commit CLAUDE.md normally because the team is presumed to share the tooling. (→ pre-commit-workflow-in-claude-md)