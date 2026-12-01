---
description: Checkpoint current work-in-progress state to the diary for continuity across context compression events
---

Invoke the context-capture skill. If `diary/records/` or `diary/local/` exists (3.0 records), it updates `state.md` inline. Otherwise spawn a subagent to review recent conversation context and update diary/session_context.md with what is actively in progress, what has just been completed, and what is next, keeping its session log to the current session and the one before it (by date).
