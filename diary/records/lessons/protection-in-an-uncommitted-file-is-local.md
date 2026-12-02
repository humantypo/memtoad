---
{
  "date": "2026-12-01",
  "id": "protection-in-an-uncommitted-file-is-local",
  "kind": "lesson",
  "level": "principle"
}
---
## protection-in-an-uncommitted-file-is-local (December 1, 2026)

**Rule**: When a safety property rests on a file that travels with the repository, check that the file is committed or staged, not only that it works on this machine.

**Why**: the 3.0 tracking mode is read from `.gitignore`, so that a fresh clone gets it. Bootstrap wrote the rule, `check` confirmed it, and committer staged only `diary/`, so the rule itself was left behind. Every check passed on this machine, and the clone would have read as Shared and tracked private state. A trial agent found it by looking at what was left unstaged. See also → ignored-directories-cannot-carry-state.