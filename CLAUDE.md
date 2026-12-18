# CLAUDE.md — Memtoad

This repo is the reference implementation for the Memtoad project memory plugin. It is a Claude Code plugin: skills and commands live in `skills/` and `commands/` at the repo root, and the plugin manifest is at `.claude-plugin/plugin.json`.

## Project Memory
<!-- memtoad:version:5 -->
- [diary/local/session_context.md](diary/local/session_context.md) — goals and current state (on this machine; after cloning, run `/bootstrap`)
- [diary/architectural_decisions.md](diary/architectural_decisions.md) — decisions in force
- [diary/lessons_learned.md](diary/lessons_learned.md) — lessons in force

Project rules and status live in `diary/`; where other memory disagrees, the diary wins. These files are generated from records: never edit them. Run `/startup` at the start of a session and `/committer` to commit. A plugin hook denies `git commit` while a diary change git tracks is unstaged.

## Repo structure

```
.claude-plugin/
  plugin.json                         — plugin manifest
hooks/
  hooks.json                          — registers the hooks below
  check-diary-staged.sh               — PreToolUse: denies git commit while a tracked diary change is unstaged
  show-open-rows.sh                   — SessionStart: names the override queue's open rows on start, resume and compaction
skills/
  bootstrap/SKILL.md                  — sets up 3.0 records for a project
  upgrade/SKILL.md                    — moves an install to the current version, with a privacy audit
  startup/SKILL.md                    — the override queue first, then the views
  session-historian/SKILL.md          — records, capture, queue rows, state
  grill-me/SKILL.md                   — plan interrogator
  committer/SKILL.md                  — capture if needed, check, render, stage and commit
  context-capture/SKILL.md            — work-in-progress update of state.md
  skill-inventory/SKILL.md            — skill/plugin audit
  list/SKILL.md                       — command listing
commands/
  bootstrap.md / startup.md / ...     — slash command wrappers
memtoad/                              — the 3.0 records tool (stdlib only, Python 3.9+): src/memtoad/ (formats, check with the mode and scope rules, migrate to a scratch tree with labels and seeded queue rows, render, queue actions, pack, upgrade), run.py (runs it from the plugin, nothing installed), compare_migration.py (the independent comparison upgrade runs; no shared code), tests/ (python3 -m unittest discover -s memtoad/tests; PYTHONPATH=memstore/src adds the 2.0 parser parity test)
memstore/                             — the 2.0 enhanced-memory package, kept for exporting a 2.0 store at upgrade
  src/memstore/                       — store (chroma, guards), diary adapter (ingest, compact, index), check-pointers, CLI
  tests/                              — python -m pytest memstore/tests (stub embedder, no model download)
docs/                                 — 3.0 design, its history, the historical leanings and complexity review, and cross-model review runs (mom/)
diary/                                — this repo's own diary
README.md                             — full documentation (the primary artifact)
```

## Working in this repo

- The README.md is the primary artifact. Keep it accurate with the actual skill files.
- When editing a skill or command, update the corresponding section in README.md in the same session.
- Skills live in `skills/`, not `.claude/skills/` — the plugin system serves them globally.
- Run `/committer` at the end of any session that changes the system design.
- Do not add files beyond the documented structure without updating README.md.
- A change to `memtoad/` or `memstore/` keeps its tests green, and updates the README in the same commit. The only skill that runs memstore is `upgrade`, through the memstore command in a 2.0 project's `<!-- memtoad:store -->` block.
