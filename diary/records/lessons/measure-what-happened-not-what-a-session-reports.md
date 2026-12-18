---
{
  "date": "2026-12-18",
  "id": "measure-what-happened-not-what-a-session-reports",
  "index": "A mechanism that depends on a step people skip measures nothing; check it against how sessions actually run",
  "kind": "lesson",
  "level": "detail"
}
---
## measure-what-happened-not-what-a-session-reports (December 18, 2026)

**Rule**: before relying on a mechanism that needs a session or the owner to take a step (run `/startup`, notice a miss, approve a line), check in real projects' transcripts and history whether that step is taken. Judge memtoad by the projects that use it, not by this repo.

**Why**: the queue's display point (`/startup`) and the pilot's instrument (the miss log) both depended on steps real sessions hardly took: startup ran once in two weeks across two projects, and the miss log held three of about sixteen events. Both were found only by reading what had happened, sixteen days after the release; the design had assumed them for weeks.
