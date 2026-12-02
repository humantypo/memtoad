---
name: context-capture
description: Capture current work-in-progress state to the diary for continuity across compact events. Use after significant progress, before context might be lost, or to check what was previously being worked on.
---

**Which diary.** If `diary/records/` or `diary/local/` exists, go on. If the project instead has `diary/architectural_decisions.md`, `diary/lessons_learned.md` or `diary/session_context.md` without them, it is a 1.x or 2.0 diary: say that this version of Memtoad reads 3.0 records only, and that `/upgrade` moves the diary to them, and stop. With no `diary/` at all, say that `/bootstrap` sets one up, and stop.

Run inline: don't spawn an agent, which wouldn't have this conversation, and don't edit `diary/session_context.md` or `diary/local/session_context.md`, which are generated. Update `state.md` (`diary/records/` in Shared; `diary/local/` in Hybrid and Private) as step 5 of **session-historian** says: what is in progress, what was just completed and what is next go in today's note, and Current State must not contradict it. Where step 5 would turn a dropped note into a record, keep the note instead. Then run `check` and `render`, as `python3 -I "<base>/../../memtoad/run.py" <command>` from the project root, where `<base>` is this skill's base directory. Show any errors. Nothing else is written: no records, no queue rows.
