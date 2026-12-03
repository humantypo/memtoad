# Verified facts about the current repo (memtoad 2.0.1)

**Status: historical.** A snapshot of 2.0.1, taken on 2026-11-28 as input to the leanings review. 3.0 has since replaced
most of what it describes; see the [README](../README.md) and [the design](memtoad-3.0-design.md).

- Memtoad is a Claude Code plugin: skills in `skills/*/SKILL.md` (prompts Claude executes), slash-command wrappers in
  `commands/`, one plugin hook `hooks/check-diary-staged.sh` (PreToolUse on Bash: denies `git commit` unless something
  under `diary/` is staged, exempting doc-only commits and projects with no `diary/`).
- Nine skills: startup, session-historian, grill-me, bootstrap, committer, context-capture, list, skill-inventory, tidy.
- `memstore/` is the only code: `pyproject.toml` name `memstore` 0.3.1, `requires-python >=3.12`,
  `dependencies = ["chromadb>=1.5,<2"]`, 76 tests. Subcommands: status, ingest, export, compact, index, set-label,
  upgrade-store, restore, check-pointers, reindex, import, get, search. Opt-in per project via bootstrap step 0d.
- Bootstrap step 0c offers three tracking modes (verbatim):
  - Shared — Track all three diary files. Best for solo projects or single active contributors.
  - Hybrid — Track decisions + lessons, ignore session_context.md. Recommended for teams: shared knowledge, private work state.
  - Private — Ignore entire diary/ and CLAUDE.md. Each contributor manages diary locally.
- This repo's own diary: Hybrid mode, no memstore; `architectural_decisions.md` has 16 entries, 2 labelled superseded.
- The owner is the only implementer and the only user of both real installs. The pilot install is Install B (enhanced
  memory on). Work is on branch `release/3.0`; `main` holds 2.0.1.
- 2.0 label grammar is in the heading: `## slug (June 2026; superseded by new-slug)` /
  `## slug (June 2026; retired Nov 2026: reason)`. `/tidy` proposes these with evidence and writes only on confirmation.
