---
{
  "date": "2026-11-30",
  "id": "commands-in-skills-need-literal-quoting",
  "kind": "lesson",
  "level": "principle"
}
---
## commands-in-skills-need-literal-quoting (November 30, 2026)

**Rule**: When a skill shows a command that takes free text, show it in single quotes and say how to write an apostrophe (`'\''`). Test it once with real text that holds backticks, `$` and an apostrophe.

**Why**: the skills showed `--evidence "<quote>"`. This diary's own entries are full of backticks, which a shell runs inside double quotes. The evidence check would have refused the mangled quote, but only after the commands in it had run; owners' words and reasons have no such check. Two trials missed it, because the fixtures held no backticks.