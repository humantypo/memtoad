---
{
  "date": "2026-11-30",
  "id": "failures-must-not-read-as-the-permissive-answer",
  "kind": "lesson",
  "level": "principle"
}
---
## failures-must-not-read-as-the-permissive-answer (November 30, 2026)

**Rule**: When a command's exit code answers a safety question, name every code that counts as an answer and raise on the rest. Test it with a real failure, not only a mocked one.

**Why**: `git check-ignore` exits 0 for ignored, 1 for not ignored and 128 when it failed. `memtoad migrate` treated everything except 0 as "not ignored, so tracked", so a git failure would have put a Hybrid diary's private text into tracked records. After the fix, tests that mocked the failure still passed with the exit-code check removed; only tests with a corrupt index and a refused path caught that.