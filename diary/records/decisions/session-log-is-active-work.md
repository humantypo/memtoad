---
{
  "date": "2026-11-18",
  "id": "session-log-is-active-work",
  "kind": "decision",
  "level": "principle"
}
---
## session-log-is-active-work (November 18, 2026)

"Most Recent Sessions" in `session_context.md` keeps only the current session and the one before it, counted by date (a second run on the same day updates that note), plus any older note whose work is still in flight. A new **Arc** section, one line per milestone, records where the project has been. Before a note drops off, anything durable becomes a decision or lesson (allowed even in a LIGHTWEIGHT run) or an Open Item. When the file is untracked, the historian lists the dropped notes before rewriting.

**Why**: the owner's goal is a diary that shows where the project has been, the guidelines it followed and what did and did not work, without becoming a verbose journal of work done. A growing session log is exactly that journal, and its durable content belongs in the other two files. The red team found that in hybrid and private mode the file is untracked, so "git has the rest" is false and a silent trim is permanent; hence the listing. It also found that counting historian runs as sessions would make n-1 an hour old, since `/committer` runs the historian per commit. This repo's log already had a duplicated same-day heading. Without the Arc, trimming the log would have left no record of the project's path.