---
{
  "date": "2026-12-17",
  "id": "git-test-isolation-includes-xdg-ignore",
  "index": "Isolating a test repo from global git config must also set XDG_CONFIG_HOME, or the user's ignore file still applies",
  "kind": "lesson",
  "level": "detail"
}
---
## git-test-isolation-includes-xdg-ignore (December 17, 2026)

**Rule**: A test that isolates git from the developer's configuration sets `XDG_CONFIG_HOME` as well as `GIT_CONFIG_GLOBAL` and `GIT_CONFIG_NOSYSTEM`. git reads `$XDG_CONFIG_HOME/git/ignore` (by default `~/.config/git/ignore`) as `core.excludesFile` with no config file at all.

**Why**: the memtoad tests set only the two config variables. Claude Code writes `**/.claude/settings.local.json` into `~/.config/git/ignore`, so on the owner's machine that file was already ignored, and a test expecting it to be unanswered failed there while it would pass on another machine. `memtoad/tests/test_scope.py`'s `ENV` now sets all three.
