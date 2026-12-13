---
name: list
description: List all available Memtoad slash commands. Use when the user asks what commands are available, what Memtoad can do, or mentions "what commands do I have".
---

Output the following list of available Memtoad commands directly — do not spawn an agent, do not read any files.

```
Available Memtoad commands
────────────────────────────────────────
  /bootstrap          Set up 3.0 records for this project and write the first ones
  /upgrade            Move a 1.x or 2.0 install to a clean 3.0 one
  /startup            Load project context, the override queue first
  /committer          Capture if needed, then check, render, stage and commit
  /session-historian  Record the session's decisions, lessons, rows and state
  /grill-me           Stress-test a plan with diary-informed questions
  /context-capture    Checkpoint work in progress to state.md
  /skill-inventory    Audit all visible skills — local, plugin, built-in
  /list               Show this list
────────────────────────────────────────
Type /command-name to invoke. Skills are provided by the Memtoad plugin.
```
