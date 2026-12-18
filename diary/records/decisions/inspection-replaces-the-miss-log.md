---
{
  "date": "2026-12-18",
  "id": "inspection-replaces-the-miss-log",
  "index": "What 3.0b builds is decided by a read-only inspection of real projects, on the owner's request; the miss log is retired",
  "kind": "decision",
  "level": "detail"
}
---
## inspection-replaces-the-miss-log (December 18, 2026)

The miss log is retired: session-historian no longer offers miss lines, and nothing writes `misses.md`. An existing `misses.md` stays where it is, and `check` still knows the file in the scope it had, so no project's commit breaks. What 3.0b builds, and whether exit criteria 4 to 6 hold, is decided by a **read-only inspection** of projects that use memtoad (design §4.9): their git history, queues, Claude Code transcripts and auto-memory, read without writing anything in them, with scripts and output in a scratch directory, and a report of counts and one-line paraphrases. Findings are classified by the same source tags, which §5.2's triggers count. It runs on the owner's request and always before a 3.0b feature is built or the exit criteria are judged; never on a schedule. A procedure in the design, not a skill.

**Why**: in the first inspection the miss log held three of about sixteen qualifying events in two projects, and none of the pilot install's nine. It depended on a session noticing its own miss and the owner approving a line in a report full of other questions; three historian reports said "no miss line" while events had happened. The inspection found what the log missed in one pass, so the measurement the design's triggers depend on now comes from what happened rather than what was reported. This repo has little churn and isn't a proxy for real development, so it is measured in the projects that use memtoad. A skill and a schedule were offered and not chosen: a written procedure adds no mechanism, and 2.0 already rejected schedules.
