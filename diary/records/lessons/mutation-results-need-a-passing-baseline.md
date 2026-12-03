---
{
  "date": "2026-11-30",
  "id": "mutation-results-need-a-passing-baseline",
  "kind": "lesson",
  "level": "principle"
}
---
## mutation-results-need-a-passing-baseline (November 30, 2026)

**Rule**: Before trusting a mutation run, show that the unmutated code passes in the same harness, for instance with a mutant that changes nothing and must survive. "Every mutant was caught" is also what a broken harness reports.

**Why**: the step 6 run reported 0 survivors of 43 while the unmutated package was failing 16 of its own tests, because a patch had doubled the backslashes in a regex. Every mutant "failed" for that reason. It was noticed only because the test run printed in the same command; a harness run on its own would have looked perfect.