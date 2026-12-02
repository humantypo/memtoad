---
{
  "date": "2026-06",
  "id": "session-historian-inline-not-spawned",
  "kind": "decision",
  "level": "principle"
}
---
## session-historian-inline-not-spawned (June 2026)

Session-historian runs inline in the main conversation rather than as a spawned subagent.

**Why**: The main conversation at session end already has full context — every decision, every change, every discovery made during the session. Spawning a subagent to document it would require re-deriving that context from cold, which is expensive and lossy. The historian is a writing task, not a research task; it does not need its own context window. Startup spawns because it genuinely starts cold. Session-historian does not.