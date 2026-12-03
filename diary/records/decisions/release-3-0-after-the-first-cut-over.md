---
{
  "date": "2026-12-02",
  "id": "release-3-0-after-the-first-cut-over",
  "index": "3.0.0 was released after the first real cut-over, before weeks of pilot use",
  "kind": "decision",
  "level": "detail"
}
---
## release-3-0-after-the-first-cut-over (December 2, 2026)

Memtoad 3.0.0 was merged to `main` and released on December 2, 2026, the day of the first real cut-over. The owner counted that cut-over (`/upgrade` on a store-backed install, its seeded override rows, its dated lessons and its level sitting) as the pilot.

**Why**: the owner's call. The design's exit criteria wanted four weeks of use with the miss log, a cleared seeded queue and a cross-model review of a review pack before anything reached `main`. Those were not run. The migration criteria were: the migration and the independent comparison passed on both real installs, this repo and the fixtures. The unrun criteria stay the check on 3.0 in real use, and their findings are what decide 3.0b (design §5.1, §5.2).
