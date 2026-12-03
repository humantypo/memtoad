---
{
  "date": "2026-06",
  "id": "bootstrap-owns-project-init",
  "kind": "decision",
  "level": "principle"
}
---
## bootstrap-owns-project-init (June 2026)

The `bootstrap` skill handles complete project initialization — creating `diary/`, injecting the CLAUDE.md section, and configuring `.gitignore` — in addition to populating diary content.

**Why**: Before this change, project setup required running `install.sh` (a bash script) before opening Claude Code. With the plugin architecture, there is no install script per project. Bootstrap is already the first command a user runs; extending it with an idempotent Phase 0 setup removes the external dependency and makes the experience purely in-Claude. The setup steps (file creation, CLAUDE.md injection, .gitignore config) are safe to re-run and detect existing state before acting.