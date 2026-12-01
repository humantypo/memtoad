---
name: context-capture
description: Capture current work-in-progress state to the diary for continuity across compact events. Use after significant progress, before context might be lost, or to check what was previously being worked on.
---

**If `diary/records/` or `diary/local/` exists, the project has 3.0 records.** Run inline: don't spawn an agent, which wouldn't have this conversation, and don't edit `diary/session_context.md` or `diary/local/session_context.md`, which are generated. Update `state.md` (`diary/records/` in Shared; `diary/local/` in Hybrid and Private) as step 5 of **session-historian**'s "With 3.0 records" says: what is in progress, what was just completed and what is next go in today's note, and Current State must not contradict it. Where step 5 would turn a dropped note into a record, keep the note instead. Then run `check` and `render`, as `python3 -I "<base>/../../memtoad/run.py" <command>` from the project root, where `<base>` is this skill's base directory. Show any errors. Nothing else is written: no records, no queue rows. Stop here.

In a 2.0 diary, use the Agent tool to spawn the `context-capture` subagent with this prompt:

"Capture the current session state. Review recent conversation context, update diary/session_context.md with what is actively in progress, what has just been completed, and what is next. Mark any previously active items that are now done. Keep 'Most Recent Sessions' to the current session and the one before it, counted by date: update today's note in place rather than adding a second heading for the same day. Move anything still unfinished from an older note into Open Items rather than keeping the old note."
