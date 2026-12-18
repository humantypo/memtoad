---
{
  "date": "2026-12-18",
  "id": "open-rows-named-at-every-session-start",
  "index": "A SessionStart hook names the open rows on every start, resume, clear, compaction and fork; /startup still gives the full listing",
  "kind": "decision",
  "level": "detail"
}
---
## open-rows-named-at-every-session-start (December 18, 2026)

The plugin ships a second hook, `hooks/show-open-rows.sh`, on `SessionStart` with no matcher, so it runs on every start, resume, clear, compaction and fork. It runs `memtoad queue list --brief` in the project and its output goes into Claude's context: one line per open row (the rule that may no longer hold and what may override it), an instruction not to treat those rules as in force and to offer to settle the rows before other work, and a note when the queue can't be read in full. After a compaction (`source` is `compact`) the same lines come with softer wording (`--after-compaction`): still not in force, but don't interrupt the task in hand, offer at the next natural break, and don't raise a row the owner already chose to leave open this session; if the tool fails outright, the hook says the queue couldn't be read rather than print nothing, so a crash never looks like an empty queue. It prints nothing when the project has no 3.x diary, when `python3` is missing or older than 3.9, or when no row is open, and it always exits 0. `/startup` still shows every row in full, with its evidence and actions, and works them with the owner; the hook doesn't settle anything.

**Why**: a one-time read-only inspection of two real projects (2026-12-18) found that the 3.x `/startup` had run once in two weeks, with no row open: sessions run for days across compactions and start with a task, grill-me or "what's next?". Open rows were settled within the hour when an agent raised them mid-session with evidence and a recommendation, and waited six days when left "for the next startup", during which the view still showed the rule as in force. The queue's promise (shown until settled) rested on a step people don't take. One line per row keeps the context small (seven rows, the most open in any project, came to about 2,200 characters), and the full evidence stays one command away. Long sessions compact several times a day, so asking to stop work at each compaction would re-ask about rows the owner chose to leave open and teach them to tune the list out; the owner chose the softer wording there. Making `/startup` mandatory or putting rows in a rendered view were not chosen: a view changes only at render, and the hook fires exactly at the moments real sessions go through.
