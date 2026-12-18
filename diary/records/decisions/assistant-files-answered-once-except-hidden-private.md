---
{
  "date": "2026-12-18",
  "id": "assistant-files-answered-once-except-hidden-private",
  "index": "Each AI assistant file gets one answer in .gitignore, or in .git/info/exclude in a Private project that keeps memtoad hidden from git; the diary is staged by name",
  "kind": "decision",
  "level": "detail",
  "supersedes": [
    "assistant-files-answered-once"
  ]
}
---
## assistant-files-answered-once-except-hidden-private (December 18, 2026)

No conversation reaches git unless the owner said so, from 3.2.0:
- **Files that may hold a conversation, this machine's settings or what a browser tool saw** (`ASSISTANT_LOCAL` in `memtoad/src/memtoad/scope.py`): in Hybrid and Private, bootstrap ignores them, and `/upgrade` adds the rules a project set up earlier lacks, leaving out one git tracks, one kept with `!entry`, or one a rule that answers for the project already covers. One git tracks without a `!` rule is an error. In Shared they are asked about as possible privacy leaks, never an error.
- **Every other assistant directory or settings file** (`ASSISTANT_CHOICE`: `.claude/`, `.cursor/`, `.mcp.json` and the like) is asked about once in Hybrid and Private. A Shared project may track them on purpose, and isn't asked.
- **The question:** `memtoad check` prints an `ask:` line while no rule that answers for the project covers a file. That is a rule in the repository's `.gitignore`; a rule in `.git/info/exclude` or a global file protects one machine and doesn't count. `/committer`, bootstrap and `/upgrade` (as a one-time audit) ask the owner: ignore writes the entry (and untracks it), keep writes `!entry`. Either answer travels with clones, and the question doesn't come back. Root instruction files (`CLAUDE.md`, `AGENTS.md`) aren't asked about: they carry the project's direction, and in Hybrid `CLAUDE.md` holds the Project Memory section.
- **The hidden project, the one exception:** a Private project whose diary is ignored through `.git/info/exclude` keeps memtoad out of git on purpose. There `check` says memtoad is hidden and that a clone has none of its rules, without a warning; a rule in `.git/info/exclude` answers the question; and upgrade and the committer write the assistant rules and the answers to `.git/info/exclude`, never to `.gitignore`.
- **The diary is staged by name.** `check` and `upgrade` print `git add -A -- diary/records <views>`, and the hook looks only at those paths. A file in `diary/` that isn't the diary's is an error while git would track it or has it staged.

These checks run only from the `check` command; `render`, the queue and `upgrade` share `check.run` and aren't held up by them.

**Why**: the owner found, by inspecting a Hybrid project's repository by hand, assistant directories and a notes file in `diary/` that `git add diary/` and ordinary staging would commit, and said conversation content must never reach git in any circumstance. Flagging such files at every commit was rejected: it has no closure, so the owner must skip them every time, which is annoying and invites the mistake. A question whose answer is written into `.gitignore` is asked once, and a negated rule records "keep" without new state. `/upgrade` runs it as an audit so a project set up before 3.2 gets the rules and the questions without waiting for a commit. A rule in a global file was first counted as an answer, which hid the most common file, `.claude/settings.local.json`, that Claude Code ignores globally (→ protection-in-an-uncommitted-file-is-local). Running the checks inside `check.run` first made an old tracked `.claude/settings.local.json` roll back an upgrade (→ a-check-must-not-block-its-own-remedy). The hidden project is the owner's choice: in it even a `.gitignore` line would tell others that private notes are kept, so writing the rules there would defeat the point, and asking about every assistant file at every commit, because no `.gitignore` rule could ever answer, has no closure.
